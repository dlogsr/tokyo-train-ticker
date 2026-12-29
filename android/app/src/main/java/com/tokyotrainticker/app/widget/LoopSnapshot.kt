package com.tokyotrainticker.app.widget

import org.json.JSONArray
import org.json.JSONObject

/** The parts of the backend's /api/loop/JY response the widget draws. */
class LoopSnapshot private constructor(
    val demo: Boolean,
    val stations: List<LoopStation>,
    val trainNumber: String,
    val handoffFrom: String?,
    val inner: Boolean,
    val phase: String, // next | arriving | stopped
    val nextIdx: Int,
    val delayMin: Int,
    val boundFor: List<Int>,
    val etas: List<Pair<Int, Int>>, // station index to minutes, in travel order
) {
    fun penstaRoutineAfter(previous: LoopSnapshot?, routine: PenstaRoutine): PenstaRoutine {
        if (previous == null) return routine
        val sameTrain = demo == previous.demo && inner == previous.inner &&
            (trainNumber == previous.trainNumber || handoffFrom == previous.trainNumber)
        return if (sameTrain && nextIdx == previous.nextIdx) routine else routine.advance()
    }

    companion object {
        /** Null when the response isn't a loop snapshot (old backend) or no train is running. */
        fun parse(json: String): LoopSnapshot? = runCatching {
            val o = JSONObject(json)
            val t = o.getJSONObject("tracked")
            LoopSnapshot(
                demo = o.optBoolean("demo"),
                stations = o.getJSONArray("stations").objects().map {
                    LoopStation(
                        number = it.getString("code").drop(2),
                        nameEn = it.getString("name_en"),
                        nameJa = it.getString("name_ja"),
                    )
                },
                trainNumber = t.getString("train_number").also { require(!t.isNull("train_number") && it.isNotBlank()) },
                handoffFrom = if (t.isNull("handoff_from")) null else t.getString("handoff_from"),
                inner = t.getString("direction").let {
                    require(it == "inner" || it == "outer")
                    it == "inner"
                },
                phase = t.getString("phase"),
                nextIdx = t.getInt("next_idx"),
                delayMin = t.optInt("delay_min"),
                boundFor = t.getJSONArray("bound_for").let { a -> (0 until a.length()).map(a::getInt) },
                etas = t.getJSONArray("etas").objects().map { it.getInt("idx") to it.getInt("min") },
            ).also { snap ->
                val indices = snap.stations.indices
                require(snap.nextIdx in indices && snap.boundFor.all { it in indices } &&
                    snap.etas.all { (idx, _) -> idx in indices })
            }
        }.getOrNull()

        private fun JSONArray.objects() = (0 until length()).map(::getJSONObject)
    }
}

// Declaration order is the cycle order and the order of the atlas's three column groups.
enum class PenstaRoutine {
    WAVE, CONDUCTOR, WADDLE;

    fun advance(): PenstaRoutine = entries[(ordinal + 1) % entries.size]
}

class LoopStation(val number: String, val nameEn: String, val nameJa: String) {
    val major get() = number in MAJOR

    private companion object {
        val MAJOR = setOf("01", "05", "13", "17", "20", "25")
    }
}
