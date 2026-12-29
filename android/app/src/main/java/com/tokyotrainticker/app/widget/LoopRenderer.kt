package com.tokyotrainticker.app.widget

import android.content.res.Resources
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffColorFilter
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Typeface
import com.tokyotrainticker.app.R
import java.util.Locale
import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin

/**
 * Draws the Yamanote loop in the style of the in-train display — the widget's
 * counterpart of frontend/js/loop.js. RemoteViews can't host custom views, so the
 * whole scene is one bitmap.
 *
 * Coordinates are virtual pixels: 320 wide for the map and strip, with the height
 * following the widget's shape. Narrow (2x2) widgets get a simpler list of stops.
 */
class LoopRenderer(
    private val snap: LoopSnapshot,
    private val english: Boolean,
    private val dark: Boolean,
    private val updatedAt: String,
) {
    private class Theme(
        val head: Int, val body: Int, val text: Int, val note: Int,
        val green: Int, val edge: Int, val red: Int, val chip: Int,
    )

    private val th = if (dark) DARK else LIGHT
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG).apply { textLocale = Locale.JAPAN }
    private lateinit var c: Canvas
    private var h = 0f
    private var headH = 0f

    private val stopped = snap.phase == "stopped"
    private val next = snap.stations[snap.nextIdx]

    fun draw(
        widthPx: Int, heightPx: Int, strip: Boolean, cornerPx: Float,
        resources: Resources, routine: PenstaRoutine,
    ): Bitmap {
        val bitmap = Bitmap.createBitmap(widthPx, heightPx, Bitmap.Config.ARGB_8888)
        c = Canvas(bitmap)
        c.clipPath(Path().apply {
            addRoundRect(RectF(0f, 0f, widthPx.toFloat(), heightPx.toFloat()), cornerPx, cornerPx, Path.Direction.CW)
        })
        c.drawColor(th.body)
        val compact = widthPx < heightPx * 1.35f
        val w = if (compact) COMPACT_W else W
        val scale = widthPx / w
        c.scale(scale, scale)
        h = heightPx / scale
        headH = if (compact) 50f else (h * 0.28f).coerceIn(44f, 58f)
        when {
            compact -> drawStopList()
            strip -> {
                drawStrip()
                loadPenstaAtlas(resources)?.let { drawPensta(it, routine) }
            }
            else -> drawMap()
        }
        if (compact) drawCompactHeader() else drawHeader()
        return bitmap
    }

    // ── Primitives ───────────────────────────────────────────────────────────

    private fun font(size: Float, bold: Boolean) {
        paint.textSize = size
        paint.typeface = if (bold) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
    }

    private fun fit(s: String, maxW: Float, size: Float, bold: Boolean): Float {
        font(size, bold)
        val w = paint.measureText(s)
        return if (w > maxW) size * maxW / w else size
    }

    private fun text(
        x: Float, y: Float, s: String, size: Float, color: Int,
        bold: Boolean = false, align: Paint.Align = Paint.Align.LEFT,
    ) {
        font(size, bold)
        paint.style = Paint.Style.FILL
        paint.color = color
        paint.textAlign = align
        c.drawText(s, x, y, paint)
    }

    private fun fill(color: Int): Paint = paint.apply { style = Paint.Style.FILL; this.color = color }

    private fun stroke(color: Int, width: Float): Paint =
        paint.apply { style = Paint.Style.STROKE; this.color = color; strokeWidth = width }

    private fun name(s: LoopStation) =
        if (english) s.nameEn else if (s.nameJa.length == 2) s.nameJa.toList().joinToString("　") else s.nameJa

    private fun badge(x: Float, y: Float, s: LoopStation, size: Float) {
        val r = RectF(x, y, x + size, y + size * 1.12f)
        c.drawRoundRect(r, size * .13f, size * .13f, fill(th.chip))
        c.drawRoundRect(r, size * .13f, size * .13f, stroke(th.green, size * .1f))
        text(x + size / 2, y + size * .48f, "JY", size * .36f, INK, true, Paint.Align.CENTER)
        text(x + size / 2, y + size * .97f, s.number, size * .47f, INK, true, Paint.Align.CENTER)
    }

    private fun bubble(x: Float, y: Float, r: Float, minutes: Int, first: Boolean) {
        c.drawCircle(x, y, r, fill(if (first) YELLOW else th.chip))
        text(x, y + r * .45f, minutes.toString(), r * 1.25f, INK, true, Paint.Align.CENTER)
    }

    /** Points along the direction of travel. Moving: chevron. Stopped: pentagon with a dot. */
    private fun marker(x: Float, y: Float, angle: Float, r: Float) {
        c.save()
        c.translate(x, y)
        c.rotate(angle * 180f / PI.toFloat())
        val shape = if (stopped) PENTAGON else CHEVRON
        val path = Path().apply {
            shape.forEachIndexed { i, (px, py) -> if (i == 0) moveTo(px * r, py * r) else lineTo(px * r, py * r) }
            close()
        }
        c.drawPath(path, fill(th.red))
        if (stopped) {
            c.drawPath(path, stroke(Color.WHITE, 1f))
            c.drawCircle(0f, 0f, r * .32f, fill(Color.WHITE))
        }
        c.restore()
    }

    // ── Headers ──────────────────────────────────────────────────────────────

    private fun label() = when (snap.phase) {
        "stopped" -> if (english) "Now stopping at" else "ただいま"
        "arriving" -> if (english) "Arriving at" else "まもなく"
        else -> if (english) "Next" else "つぎは"
    }

    private fun drawHeader() {
        val k = headH / 58f
        c.drawRect(0f, 0f, W, headH, fill(th.head))
        val bound = snap.boundFor.map { snap.stations[it] }
        if (english) {
            text(6f, 24 * k, "Bound for", 7.5f, HEAD_DIM)
            bound.forEachIndexed { i, b ->
                val line = b.nameEn + if (i < bound.lastIndex) " &" else ""
                text(6f, (36 + i * 12) * k, line, fit(line, 77f, 10.5f * k.coerceAtLeast(.85f), false), Color.WHITE)
            }
        } else {
            val line = bound.joinToString("・") { it.nameJa }
            text(82f, 35 * k, line, fit(line, 76f, 15f, false), Color.WHITE, align = Paint.Align.RIGHT)
            text(82f, 49 * k, "方面", 9f, Color.WHITE, align = Paint.Align.RIGHT)
        }
        c.drawRect(86f, 4f, 97f, headH - 4, fill(th.green))
        text(102f, 14 * k + 1, label(), 10.5f, Color.WHITE)
        badge(103f, headH - 6 - 24 * k * 1.12f - 1, next, 24 * k)
        val n = name(next)
        text(222f, headH - 9 * k, n, fit(n, 184f, 31f * k, true), Color.WHITE, true, Paint.Align.CENTER)
        drawStatus(314f, 11f)
    }

    /** Update time and train number. The widget isn't continuous, so say how old it is. */
    private fun drawStatus(right: Float, y: Float) {
        val late = if (snap.delayMin > 0) " +${snap.delayMin}m" else ""
        val s = (if (snap.demo) "DEMO " else "") + snap.trainNumber + late + "  " + updatedAt
        text(right, y, s, 7.5f, if (snap.delayMin > 0) LATE else HEAD_DIM, align = Paint.Align.RIGHT)
    }

    private fun drawCompactHeader() {
        c.drawRect(0f, 0f, COMPACT_W, headH, fill(th.head))
        c.drawRect(8f, 6f, 14f, headH - 6, fill(th.green))
        text(20f, 15f, label(), 9f, Color.WHITE)
        badge(21f, 20f, next, 21f)
        val n = name(next)
        text(49f, 40f, n, fit(n, COMPACT_W - 57f, 21f, true), Color.WHITE, true)
        drawStatus(COMPACT_W - 8, 14f)
    }

    // ── Compact: a straight run of the next stops ────────────────────────────

    private fun drawStopList() {
        val rows = ((h - headH) / 24f).toInt().coerceIn(3, 6)
        val step = (h - headH) / (rows + .35f)
        c.drawRect(16f, headH, 36f, h, fill(th.green))
        snap.etas.take(rows).forEachIndexed { k, (idx, minutes) ->
            val y = headH + step * (k + .7f)
            if (k == 0 && stopped) marker(26f, y, PI.toFloat() / 2, 7f) else bubble(26f, y, 8f, minutes, k == 0)
            badge(44f, y - 8.4f, snap.stations[idx], 15f)
            val n = name(snap.stations[idx])
            val size = fit(n, COMPACT_W - 74f, 14f, true)
            text(66f, y + size * .37f, n, size, th.text, true)
        }
        if (!stopped) marker(26f, headH + 3.5f, PI.toFloat() / 2, 5f)
    }

    // ── Map ──────────────────────────────────────────────────────────────────

    private fun drawMap() {
        val roomy = h - headH >= 140f
        val gap = if (roomy) 27f else 23f
        val top = headH + (h - headH - gap) / 2 - 2
        val bottom = top + gap
        val r = gap / 2
        val cy = top + r
        val dx = (XR - XL) / 14f
        val labelRoom = top - headH - 11f

        // Slot 0..14: bottom row right→left (Tokyo…Shinjuku); 15..29: top row left→right.
        fun at(slot: Float): Pair<Float, Float> {
            val s = ((slot % N) + N) % N
            return when {
                s <= 14 -> XR - s * dx to bottom
                s < 15 -> (PI / 2 + (s - 14) * PI).let { XL + r * cos(it).toFloat() to cy + r * sin(it).toFloat() }
                s <= 29 -> XL + (s - 15) * dx to top
                else -> (-PI / 2 + (s - 29) * PI).let { XR + r * cos(it).toFloat() to cy + r * sin(it).toFloat() }
            }
        }

        c.drawRoundRect(RectF(XL - r, top, XR + r, bottom), r, r, stroke(th.green, TRACK))
        val dir = if (snap.inner) -1f else 1f
        for ((x, up) in listOf(XL - r to dir, XR + r to -dir)) {
            val d = if (up > 0) -1.5f else 1.5f
            c.drawPath(Path().apply {
                moveTo(x - TRACK / 2, cy - d); lineTo(x, cy + d); lineTo(x + TRACK / 2, cy - d)
            }, stroke(Color.WHITE, 1.2f))
        }

        val eta = snap.etas.toMap()
        snap.stations.forEachIndexed { i, s ->
            val slot = (N - i) % N
            val (x, y) = at(slot.toFloat())
            val above = slot >= 15
            val edge = if (above) top - 9.5f else bottom + 9.5f
            if (english) diagonal(x, edge, s, above, labelRoom) else vertical(x, edge, s, above, labelRoom)
            if (i == snap.nextIdx && stopped) return@forEachIndexed // the marker sits here
            val m = eta[i]
            if (m != null && m <= MAX_MIN) bubble(x, y, 6.6f, m, i == snap.nextIdx)
            else c.drawCircle(x, y, 2.4f, fill(th.chip))
        }

        val ts = (N - snap.nextIdx) % N - if (stopped) 0f else .5f * dir
        val (mx, my) = at(ts)
        val (ax, ay) = at(ts + .02f * dir)
        val (bx, by) = at(ts - .02f * dir)
        marker(mx, my, atan2(ay - by, ax - bx), if (stopped) 7f else TRACK / 2)
    }

    /** Kanji stacked vertically; long names take two columns, read right to left. */
    private fun vertical(x: Float, edge: Float, s: LoopStation, above: Boolean, room: Float) {
        val chars = s.nameJa.replace('ー', '｜')
        val cols = if (chars.length > 5) listOf(chars.take(2), chars.drop(2)) else listOf(chars)
        val step = min(room / 4.1f, 9.4f).let { if (cols.size > 1) it * .7f else it }
        cols.forEachIndexed { ci, col ->
            val cx = x + if (cols.size == 1) 0f else if (ci == 0) 4f else -3.5f
            col.forEachIndexed { k, ch ->
                val y = if (above) edge - (col.length - k - 1) * step else edge + (k + 1) * step - 1
                text(cx, y, ch.toString(), step * .96f, th.text, s.major, Paint.Align.CENTER)
            }
        }
    }

    private fun diagonal(x: Float, edge: Float, s: LoopStation, above: Boolean, room: Float) {
        c.save()
        c.translate(x + if (above) 1f else 3f, edge + if (above) 0f else 4f)
        c.rotate(-60f)
        val size = fit(s.nameEn, room / .9f, 8f, s.major)
        text(0f, 0f, s.nameEn, size, th.text, s.major, if (above) Paint.Align.LEFT else Paint.Align.RIGHT)
        c.restore()
    }

    // ── Strip: the band lies between two quadratic curves ────────────────────

    private fun drawStrip() {
        val body = h - headH
        val k = (body / 150f).coerceIn(.75f, 1.15f)
        fun fx(x: Float) = if (snap.inner) x else W - x
        fun sy(y: Float) = headH + y * body / 158f
        fun quad(p: FloatArray, u: Float): Pair<Float, Float> {
            val a = (1 - u).pow(2); val b = 2 * u * (1 - u); val d = u * u
            return a * p[0] + b * p[2] + d * p[4] to sy(a * p[1] + b * p[3] + d * p[5])
        }
        fun mid(u: Float): Pair<Float, Float> {
            val (ax, ay) = quad(OUTER, u); val (bx, by) = quad(INNER, u)
            return (ax + bx) / 2 to (ay + by) / 2
        }
        fun outerX(y: Float): Float {
            var lo = 0f; var hi = 1f
            repeat(16) { val m = (lo + hi) / 2; if (quad(OUTER, m).second < y) lo = m else hi = m }
            return quad(OUTER, lo).first
        }

        c.drawPath(Path().apply {
            moveTo(fx(OUTER[0]), sy(OUTER[1]))
            quadTo(fx(OUTER[2]), sy(OUTER[3]), fx(OUTER[4]), sy(OUTER[5]))
            lineTo(fx(INNER[4]), sy(INNER[5]))
            quadTo(fx(INNER[2]), sy(INNER[3]), fx(INNER[0]), sy(INNER[1]))
            close()
        }, fill(th.green))
        c.drawPath(Path().apply {
            moveTo(fx(INNER[0]), sy(INNER[1]))
            quadTo(fx(INNER[2]), sy(INNER[3]), fx(INNER[4]), sy(INNER[5]))
        }, stroke(th.edge, 1.6f))

        val align = if (snap.inner) Paint.Align.LEFT else Paint.Align.RIGHT
        snap.etas.take(ROWS.size).forEachIndexed { i, (idx, minutes) ->
            val (u, r, f) = ROWS[i]
            val (cx, cy) = mid(u)
            if (!(i == 0 && stopped)) bubble(fx(cx), cy, r * k.coerceAtMost(1f), minutes, i == 0)
            val bs = f * .85f * k
            val lx = outerX(cy) + 5
            badge(if (snap.inner) lx else W - lx - bs, cy - bs * .56f, snap.stations[idx], bs)
            val nx = lx + bs + 3
            val n = name(snap.stations[idx])
            val size = fit(n, W - nx - 5, f * k, true)
            text(fx(nx), cy + size * .37f, n, size, th.text, true, align)
        }

        val mu = if (stopped) ROWS[0].first else .94f
        val (mx, my) = mid(mu)
        val (ax, ay) = mid(mu - .02f)
        marker(fx(mx), my, atan2(ay - my, fx(ax) - fx(mx)), if (stopped) 11f * k else 9f * k)
    }

    private fun drawPensta(atlas: Bitmap, routine: PenstaRoutine) {
        val phase = when (snap.phase) {
            "arriving" -> 1
            "stopped" -> 2
            else -> 0
        }
        // RemoteViews shows a static bitmap: use the representative frame in the first row.
        val left = (routine.ordinal * 3 + phase) * PENSTA_CELL
        val src = Rect(left, 0, left + PENSTA_CELL, PENSTA_CELL)
        // Stay inside the curve when the widget body is shallow.
        val body = h - headH
        if (body <= 0f) return
        val scale = 1.5f * (body / 165f).coerceAtMost(1f)
        val dst = RectF(-24f * scale, -46f * scale, 24f * scale, 2f * scale)
        val spritePaint = Paint(Paint.FILTER_BITMAP_FLAG)

        c.save()
        c.translate(if (snap.inner) 134f else W - 134f, h + 2f)
        if (snap.inner) c.scale(-1f, 1f)
        if (dark) {
            // Offset copies of the alpha silhouette give dark art a light outline on a bitmap Canvas.
            spritePaint.colorFilter = PorterDuffColorFilter(th.text, PorterDuff.Mode.SRC_IN)
            for ((dx, dy) in PENSTA_OUTLINE) {
                dst.offset(dx, dy)
                c.drawBitmap(atlas, src, dst, spritePaint)
                dst.offset(-dx, -dy)
            }
            spritePaint.colorFilter = null
        }
        c.drawBitmap(atlas, src, dst, spritePaint)
        c.restore()
    }

    private companion object {
        const val PENSTA_CELL = 144
        val PENSTA_OUTLINE = listOf(-1f to 0f, 1f to 0f, 0f to -1f, 0f to 1f)
        var penstaAtlas: Bitmap? = null

        @Synchronized
        fun loadPenstaAtlas(resources: Resources): Bitmap? =
            penstaAtlas ?: BitmapFactory.decodeResource(resources, R.drawable.pensta_frames).also { penstaAtlas = it }

        const val W = 320f
        const val COMPACT_W = 170f
        const val N = 30
        const val XL = 24f
        const val XR = 296f
        const val TRACK = 11f
        const val MAX_MIN = 30 // beyond this the map shows plain dots

        val INK = Color.parseColor("#1c2026")
        val YELLOW = Color.parseColor("#f7b519")
        val LATE = Color.parseColor("#ffb347")
        val HEAD_DIM = Color.parseColor("#aeb1b0")
        val LIGHT = theme("#2c2f2d", "#eceef6", "#1c2026", "#4a4f58", "#62b33a", "#3f8a22", "#8e1420", "#ffffff")
        val DARK = theme("#1b1e21", "#0b0d10", "#dfe3e8", "#7d848e", "#4a932b", "#2f6619", "#a3182a", "#dfe3e8")

        fun theme(vararg hex: String) = hex.map(Color::parseColor).let {
            Theme(it[0], it[1], it[2], it[3], it[4], it[5], it[6], it[7])
        }

        // Quadratic control points as x,y pairs; y is measured from the header
        val OUTER = floatArrayOf(88f, 0f, 190f, 23f, 238f, 158f)
        val INNER = floatArrayOf(4f, 0f, 140f, 13f, 186f, 158f)
        val ROWS = listOf( // position on the band, bubble radius, name size
            Triple(.80f, 10f, 18f), Triple(.655f, 9f, 16.5f), Triple(.515f, 8f, 14.5f),
            Triple(.38f, 7f, 12.5f), Triple(.255f, 6f, 11f),
        )
        val PENTAGON = listOf(-1f to -1f, .6f to -1f, 1.3f to 0f, .6f to 1f, -1f to 1f)
        val CHEVRON = listOf(-.7f to -1f, .1f to -1f, .7f to 0f, .1f to 1f, -.7f to 1f, -.1f to 0f)
    }
}
