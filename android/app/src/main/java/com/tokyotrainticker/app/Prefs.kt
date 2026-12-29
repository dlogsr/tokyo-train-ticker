package com.tokyotrainticker.app

import android.content.Context
import com.tokyotrainticker.app.widget.PenstaRoutine

/**
 * Small SharedPreferences wrapper. Two scopes:
 *  - app-wide backend URL (used by MainActivity's WebView)
 *  - per-widget station id (each home-screen widget instance can watch a
 *    different station), keyed by appWidgetId, plus the loop-mode settings
 */
object Prefs {
    private const val FILE = "tokyo_train_ticker_prefs"
    const val DEFAULT_BACKEND_URL = "https://tokyo-train-ticker-production.up.railway.app/"

    private const val KEY_BACKEND_URL = "backend_url"
    private const val KEY_STATION_PREFIX = "widget_station_"
    private const val KEY_STATION_NAME_PREFIX = "widget_station_name_"

    fun getBackendUrl(context: Context): String =
        prefs(context).getString(KEY_BACKEND_URL, "") ?: ""

    @Synchronized
    fun setBackendUrl(context: Context, url: String) {
        prefs(context).edit().putString(KEY_BACKEND_URL, url.trim()).apply()
    }

    fun getWidgetStationId(context: Context, appWidgetId: Int): String? =
        prefs(context).getString(KEY_STATION_PREFIX + appWidgetId, null)

    fun getWidgetStationName(context: Context, appWidgetId: Int): String =
        prefs(context).getString(KEY_STATION_NAME_PREFIX + appWidgetId, "") ?: ""

    @Synchronized
    fun setWidgetStation(context: Context, appWidgetId: Int, stationId: String, stationName: String) {
        val cache = getLoopCache(context, appWidgetId)
        prefs(context).edit().apply {
            // Preserve the origin of a legacy cache before replacing the station preference.
            if (cache != null) putString("widget_loop_home_$appWidgetId", cache.home)
            putString(KEY_STATION_PREFIX + appWidgetId, stationId)
            putString(KEY_STATION_NAME_PREFIX + appWidgetId, stationName)
        }.apply()
    }

    // ── Yamanote loop mode (the station above is where the tracked train is picked) ──

    fun isWidgetLoop(context: Context, id: Int) = prefs(context).getBoolean("widget_loop_$id", false)
    fun isLoopDark(context: Context, id: Int) = prefs(context).getBoolean("widget_loop_dark_$id", true)
    fun isLoopEnglish(context: Context, id: Int) = prefs(context).getBoolean("widget_loop_english_$id", true)
    fun isLoopStrip(context: Context, id: Int) = prefs(context).getBoolean("widget_loop_strip_$id", false)

    @Synchronized
    fun setWidgetLoop(context: Context, id: Int, loop: Boolean, dark: Boolean, english: Boolean) {
        prefs(context).edit()
            .putBoolean("widget_loop_$id", loop)
            .putBoolean("widget_loop_dark_$id", dark)
            .putBoolean("widget_loop_english_$id", english)
            .apply()
    }

    fun toggleLoopStrip(context: Context, id: Int) {
        prefs(context).edit().putBoolean("widget_loop_strip_$id", !isLoopStrip(context, id)).apply()
    }

    /** Last good loop response and its Pensta routine; home lets a station change pick a new train. */
    data class LoopCache(val json: String, val time: Long, val home: String?, val routine: PenstaRoutine)

    @Synchronized
    fun getLoopCache(context: Context, id: Int): LoopCache? = with(prefs(context)) {
        val json = getString("widget_loop_json_$id", null) ?: return null
        val routine = getString("widget_loop_pensta_$id", null)
        LoopCache(
            json, getLong("widget_loop_time_$id", 0),
            getString("widget_loop_home_$id", getWidgetStationId(context, id)),
            PenstaRoutine.entries.firstOrNull { it.name == routine } ?: PenstaRoutine.WAVE,
        )
    }

    @Synchronized
    fun setLoopCache(
        context: Context, id: Int, home: String, backendUrl: String,
        previous: LoopCache?, json: String, routine: PenstaRoutine,
    ) {
        // Drop an in-flight response if settings or the cached snapshot changed during the fetch.
        if (!isWidgetLoop(context, id) || getWidgetStationId(context, id) != home ||
            getBackendUrl(context) != backendUrl || getLoopCache(context, id) != previous) return
        prefs(context).edit()
            .putString("widget_loop_json_$id", json)
            .putLong("widget_loop_time_$id", System.currentTimeMillis())
            .putString("widget_loop_home_$id", home)
            .putString("widget_loop_pensta_$id", routine.name)
            .apply()
    }

    @Synchronized
    fun removeWidget(context: Context, appWidgetId: Int) {
        prefs(context).edit().apply {
            remove(KEY_STATION_PREFIX + appWidgetId)
            remove(KEY_STATION_NAME_PREFIX + appWidgetId)
            for (key in listOf("", "dark_", "english_", "strip_", "json_", "time_", "home_", "pensta_")) {
                remove("widget_loop_$key$appWidgetId")
            }
        }.apply()
    }

    private fun prefs(context: Context) =
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE)
}
