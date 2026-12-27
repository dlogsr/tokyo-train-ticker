package com.tokyotrainticker.app.widget

import org.json.JSONArray
import org.json.JSONObject

/** The parts of the backend's /api/loop/JY response the widget draws. */
class LoopSnapshot private constructor(
    val demo: Boolean,
    val stations: List<LoopStation>,
    val trainNumber: String,
    val inner: Boolean,
    val phase: String, // next | arriving | stopped
    val nextIdx: Int,
    val delayMin: Int,
    val boundFor: List<Int>,
    val etas: List<Pair<Int, Int>>, // station index to minutes, in travel order
) {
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
                trainNumber = t.getString("train_number"),
                inner = t.getString("direction") == "inner",
                phase = t.getString("phase"),
                nextIdx = t.getInt("next_idx"),
                delayMin = t.optInt("delay_min"),
                boundFor = t.getJSONArray("bound_for").let { a -> (0 until a.length()).map(a::getInt) },
                etas = t.getJSONArray("etas").objects().map { it.getInt("idx") to it.getInt("min") },
            )
        }.getOrNull()

        private fun JSONArray.objects() = (0 until length()).map(::getJSONObject)
    }
}

class LoopStation(val number: String, val nameEn: String, val nameJa: String) {
    val major get() = number in MAJOR

    private companion object {
        val MAJOR = setOf("01", "05", "13", "17", "20", "25")
    }
}
