package com.example.vanina_tesla

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool
import android.os.Handler
import android.os.Looper
import android.os.SystemClock

import android.media.MediaMetadataRetriever
import android.net.Uri

private fun getRawResourceDurationMs(context: Context, rawResId: Int): Long {
    val retriever = MediaMetadataRetriever()
    return try {
        // Формируем URI ресурса res/raw/engine_start.wav
        val uri = Uri.parse("android.resource://${context.packageName}/$rawResId")
        retriever.setDataSource(context, uri)

        // Получаем длительность в миллисекундах
        val durationStr = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
        durationStr?.toLongOrNull() ?: 1000L // 1000L как дефолтное значение, если не удалось распарсить
    } catch (e: Exception) {
        1000L
    } finally {
        retriever.release()
    }
}

class EngineSoundPlayer(
    context: Context,
    rawResId: Int,          // R.raw.stable
    startRawResId: Int,     // R.raw.start
    private val onLog: (String) -> Unit = {}, // Колбэк для логирования
    var onMuteStateChanged: ((Boolean) -> Unit)? = null
) {

    private val soundPool: SoundPool
    private val soundId: Int
    private val startSoundId: Int

    private var streamId: Int = 0
    @Volatile
    var isLoaded = false
        private set
    @Volatile
    var isStartLoaded = false
        private set

    private var currentPitch = 0.8f
    private var currentVol = 0.5f

    private var transitionStartTime: Long = 0L
    private var transitionDurationMs: Long = 1000L
    private var startPitch: Float = currentPitch
    private var startVol: Float = currentVol
    private var targetPitch: Float = currentPitch
    private var targetVol: Float = currentVol

    private val pitchStepRunnable = object : Runnable {
        override fun run() {
            if (streamId == 0 || isMuted) return
            val now = SystemClock.uptimeMillis()
            val elapsed = now - transitionStartTime
            val fraction = if (transitionDurationMs <= 0L) 1f else (elapsed.toFloat() / transitionDurationMs).coerceIn(0f, 1f)

            currentPitch = startPitch + fraction * (targetPitch - startPitch)
            currentVol = startVol + fraction * (targetVol - startVol)

            soundPool.setRate(streamId, currentPitch)
            adjustVolume()

            if (fraction < 1f) {
                mainHandler.postDelayed(this, 25L)
            }
        }
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    @Volatile
    private var isStarting = false
    @Volatile
    var isMuted = true
        private set

    private var startAudioRunnable: Runnable? = null
    private val startSoundDurationMs: Long = getRawResourceDurationMs(context, startRawResId)


    init {
        val audioAttributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()

        soundPool = SoundPool.Builder()
            .setMaxStreams(2) // Минимум 2 потока для одновременной/последовательной игры
            .setAudioAttributes(audioAttributes)
            .build()

        soundPool.setOnLoadCompleteListener(::onSoundLoaded)

        // Загружаем оба звуковых файла
        soundId = soundPool.load(context, rawResId, 1)
        startSoundId = soundPool.load(context, startRawResId, 1)
    }

    private fun onSoundLoaded(soundPool: SoundPool, sampleId: Int, status: Int) {
        if (status != 0) return

        if (sampleId == soundId) {
            isLoaded = true
            // Запускаем бесконечный цикл холостого хода с нулевой или текущей громкостью
            streamId = soundPool.play(soundId, currentVol, currentVol, 1, -1, currentPitch)
            adjustVolume()
        } else if (sampleId == startSoundId) {
            isStartLoaded = true
        }
    }
    private fun log(message: String) {
        onLog(message)
    }
    private fun adjustVolume() {
        if (streamId != 0) {
            // Если звук замучен ИЛИ прямо сейчас идет запуск двигателя — громкость stable должна быть 0
            val vol = if (isMuted || isStarting) 0f else currentVol
            //log("adjustVolume isMuted=$isMuted isStarting=$isStarting currentVol=$currentVol -> setVol=$vol")
            soundPool.setVolume(streamId, vol, vol)
        } else {
            log("adjustVolume SKIPPED: streamId is 0!")
        }
    }

    /**
     * Включение / выключение звука.
     * При переходе из Muted (true) -> Unmuted (false) сначала играет звук старта.
     */
    fun setMuted(muted: Boolean) {
        mainHandler.post {
            if (isMuted == muted) return@post

            val wasMuted = isMuted
            isMuted = muted
            log("setMuted: wasMuted=$wasMuted -> isMuted=$isMuted | isStarting=$isStarting | streamId=$streamId")
            // Уведомляем UI (гарантированно на главный поток через mainHandler)
            onMuteStateChanged?.invoke(isMuted)

            if (wasMuted && !isMuted) {
                // 1. На всякий случай останавливаем старый мертвый поток, если он остался
                if (streamId != 0) {
                    soundPool.stop(streamId)
                    streamId = 0
                }

                if (isStartLoaded) {
                    log("soundPool.play(startSoundId)")
                    isStarting = true // Включаем режим старта
                    val startStream = soundPool.play(startSoundId, 1.0F, 1.0F, 2, 0, 1.0f)
                    log("startSound play returned streamId=$startStream")
                }

                startAudioRunnable?.let { mainHandler.removeCallbacks(it) }

                startAudioRunnable = Runnable {
                    log("postDelayed triggered: resetting isStarting to false")
                    isStarting = false // Старт завершен
                    if (!isMuted) {
                        if (isLoaded) {
                            streamId = soundPool.play(soundId, 0f, 0f, 1, -1, currentPitch) // или soundId вместо idForSoundPool
                            log("Loop sound re-triggered, new streamId=$streamId")
                        }
                        adjustVolume() // Вот теперь включаем stable!
                    } else {
                        log("postDelayed: condition (!isMuted) failed, sound stays muted")
                    }
                }
                mainHandler.postDelayed(startAudioRunnable!!, startSoundDurationMs)

            } else if (isMuted) {
                log("Muting sound: resetting isStarting=false, removing callbacks and canceling transition")
                isStarting = false

                // 1. Отменяем отложенный колбэк старта
                startAudioRunnable?.let { mainHandler.removeCallbacks(it) }

                // 2. КРИТИЧЕСКИ ВАЖНО: останавливаем текущий шаг изменения скорости/громкости
                mainHandler.removeCallbacks(pitchStepRunnable)

                // 3. Принудительно глушим поток
                adjustVolume()
            }
        }
    }
    fun updateSpeed(speed: Float, durationMs: Long = 1000L) {
        if (!isLoaded || streamId == 0) {
            log("updateSpeed ignored: isLoaded=$isLoaded, streamId=$streamId")
            return
        }

        mainHandler.post {
            val clampedSpeed = speed.coerceIn(0f, 1f)
            log("updateSpeed called: rawSpeed=$speed, clamped=$clampedSpeed, isMuted=$isMuted, isStarting=$isStarting")

            val minPitch = 0.8f
            val maxPitch = 2.2f
            val newTargetPitch = minPitch + (clampedSpeed * (maxPitch - minPitch))

            val minVol = 0.5f
            val maxVol = 1.0f
            val newTargetVol = minVol + (clampedSpeed * (maxVol - minVol))

            startPitch = currentPitch
            startVol = currentVol
            targetPitch = newTargetPitch
            targetVol = newTargetVol
            transitionStartTime = SystemClock.uptimeMillis()
            transitionDurationMs = durationMs

            mainHandler.removeCallbacks(pitchStepRunnable)
            pitchStepRunnable.run()
        }
    }

    fun stop() {
        mainHandler.post {
            mainHandler.removeCallbacks(pitchStepRunnable)
            startAudioRunnable?.let { mainHandler.removeCallbacks(it) }
            if (streamId != 0) {
                soundPool.stop(streamId)
            }
            soundPool.release()
        }
    }
}
