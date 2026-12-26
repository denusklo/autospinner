package dev.autospinner.client.ui

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface

/** Puts the shapes of [PadDrawing] on a canvas. It decides nothing: each place, size and colour is in the shape. */
class ShapePen {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = Typeface.DEFAULT_BOLD
    }

    fun draw(canvas: Canvas, shapes: List<Shape>) {
        for (s in shapes) when (s) {
            is Shape.Box -> canvas.drawRect(s.left, s.top, s.right, s.bottom, fill(s.color))
            is Shape.Disc -> canvas.drawCircle(s.x, s.y, s.radius, fill(s.color))
            is Shape.Line -> canvas.drawLine(s.x1, s.y1, s.x2, s.y2, fill(s.color).apply { strokeWidth = s.width })
            is Shape.Word -> {
                fill(s.color).textSize = s.size
                val wide = paint.measureText(s.text)
                if (wide > s.most) paint.textSize = s.size * s.most / wide
                canvas.drawText(s.text, s.x, s.y - (paint.ascent() + paint.descent()) / 2, paint)
            }
        }
    }

    private fun fill(color: Int) = paint.apply { this.color = color }
}
