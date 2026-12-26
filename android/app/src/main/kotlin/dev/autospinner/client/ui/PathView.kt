package dev.autospinner.client.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import dev.autospinner.client.net.Cell

/**
 * The route above the board: a line with a green start (S) and a yellow end (E), and a red frame around each refused cell. Over the route: the ring and the sign of each rune of the owner that the plan
 * counts (work order 162).
 */
class PathView(context: Context) : View(context) {
    private var drawing: Drawing? = null
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { strokeCap = Paint.Cap.ROUND; textAlign = Paint.Align.CENTER; textSize = 44f }
    private val pen = ShapePen()

    val isEmpty get() = drawing == null

    fun set(drawing: Drawing?) {
        this.drawing = drawing
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val d = drawing ?: return
        val points = Lane.points(d.route)
        for ((color, width) in listOf(Color.BLACK to 24f, Color.WHITE to 12f)) {
            paint.color = color
            paint.strokeWidth = width
            points.zipWithNext { a, b -> canvas.drawLine(a.x, a.y, b.x, b.y, paint) }
        }
        points.firstOrNull()?.let { end(canvas, it, Color.GREEN, "S") }
        points.lastOrNull()?.let { end(canvas, it, Color.YELLOW, "E") }
        paint.style = Paint.Style.STROKE
        paint.color = Color.RED
        paint.strokeWidth = 12f
        for (c in d.red) (Cell.SIZE / 2f - 10).let { r -> canvas.drawRect(c.x - r, c.y - Place.BOARD_TOP - r, c.x + r, c.y - Place.BOARD_TOP + r, paint) }
        paint.style = Paint.Style.FILL
        pen.draw(canvas, PadDrawing.rings(d.runes, 0)) // the window of the path begins at the first row of the board
    }

    private fun end(canvas: Canvas, at: Lane.Point, color: Int, letter: String) {
        paint.color = Color.BLACK
        canvas.drawCircle(at.x, at.y, 36f, paint)
        paint.color = color
        canvas.drawCircle(at.x, at.y, 30f, paint)
        paint.color = Color.BLACK
        canvas.drawText(letter, at.x, at.y + 16, paint)
    }
}

/** The places of the line. It moves a little from the upper left to the lower right on its way, so that a cell that comes twice does not hide the first pass. */
object Lane {
    class Point(val x: Float, val y: Float)

    private const val SHIFT = 26f

    /** In pixels of the path window. */
    fun points(route: List<Cell>): List<Point> = route.mapIndexed { i, c ->
        val shift = if (route.size < 2) 0f else SHIFT * (2f * i / (route.size - 1) - 1)
        Point(c.x + shift, c.y - Place.BOARD_TOP + shift)
    }
}
