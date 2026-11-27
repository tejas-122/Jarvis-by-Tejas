"""Procedural amber reactor visualization, painted natively with Qt."""
import math
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient


def paint_core(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    w, h = widget.width(), widget.height()
    cx, cy = w / 2, h * .40
    radius = min(w * .39, h * .29)
    t = widget._tick / 30
    energy = 1.18 if widget.speaking else .62 if widget.muted else .85
    amber = QColor('#ffac35') if not widget.muted else QColor('#ba5940')
    p.fillRect(widget.rect(), QColor('#080503'))

    def color(alpha):
        c = QColor(amber)
        c.setAlpha(max(0, min(255, int(alpha))))
        return c

    def circle(r):
        return QRectF(cx-r, cy-r, 2*r, 2*r)

    # Warm atmospheric falloff under the pinprick particle field.
    glow = QRadialGradient(QPointF(cx, cy), radius * 1.8)
    glow.setColorAt(0, QColor(115, 42, 4, 170))
    glow.setColorAt(.5, QColor(60, 20, 3, 100))
    glow.setColorAt(1, QColor(8, 5, 3, 0))
    p.fillRect(widget.rect(), glow)
    for i in range(155):
        x = (i * 137.51 + math.sin(t*.15+i)*10) % max(w, 1)
        y = (i * 83.17 - t * (3 + i % 7)) % max(h, 1)
        alpha = 30 + 105 * (.5 + .5 * math.sin(t*1.3+i))
        p.setPen(QPen(color(alpha), 1))
        length = 2 + (i % 5)
        p.drawLine(QPointF(x, y), QPointF(x+length, y))
        if i % 9 == 0:
            p.setPen(QPen(color(alpha*.22), 5))
            p.drawPoint(QPointF(x, y))

    p.setBrush(Qt.BrushStyle.NoBrush)
    # Fine orbital tracks and independently rotating broken arcs.
    for i, scale in enumerate((.74, .81, .92, 1.0, 1.05, 1.13)):
        r = radius * scale
        p.setPen(QPen(color(45 + i*9), .7))
        p.drawEllipse(circle(r))
        speed = (9 + i*4) * (-1 if i % 2 else 1)
        for j in range(3):
            p.setPen(QPen(color(110 + 70 * energy), 1.7 if i % 2 else 2.5))
            p.drawArc(circle(r), int((t*speed+j*120+i*16)*16), (30+i*6)*16)
    for i in range(120):
        angle = math.radians(i*3)
        outer = radius * 1.09
        inner = outer - (9 if i % 5 == 0 else 3)
        p.setPen(QPen(color(150 if i % 5 == 0 else 55), 1))
        p.drawLine(QPointF(cx+math.cos(angle)*inner, cy+math.sin(angle)*inner),
                   QPointF(cx+math.cos(angle)*outer, cy+math.sin(angle)*outer))

    # Rotating filaments create a turbulent, luminous center without video assets.
    for i in range(42):
        angle = t*(.09+(i % 4)*.025)+i*2.39996
        reach = radius * (.25+(i % 9)*.065)
        start = radius * .16
        p.setPen(QPen(color((25+i % 7*10)*energy), 1 + i % 3))
        p.drawLine(QPointF(cx+math.cos(angle)*start, cy+math.sin(angle)*start),
                   QPointF(cx+math.cos(angle)*reach, cy+math.sin(angle)*reach))
    pulse = 1 + .035*math.sin(t*2.1) + (.04*math.sin(t*9) if widget.speaking else 0)
    orb = radius * .59 * pulse
    core = QRadialGradient(QPointF(cx, cy), orb)
    core.setColorAt(0, QColor(255, 255, 236, 255))
    core.setColorAt(.17, QColor(255, 247, 183, 255))
    core.setColorAt(.34, QColor(255, 211, 83, 245))
    core.setColorAt(.55, QColor(255, 131, 18, int(210*energy)))
    core.setColorAt(.8, QColor(250, 64, 5, 65))
    core.setColorAt(1, QColor(255, 80, 0, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(core)
    p.drawEllipse(circle(orb))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(7):
        r = radius*(.38+i*.026) + math.sin(t*2+i)*2
        p.setPen(QPen(color(110-i*10), .8))
        p.drawArc(circle(r), int((i*51-t*17)*16), 110*16)

    # Labels remain separate from the bright core for legibility.
    p.setFont(QFont('Consolas', 8))
    p.setPen(QColor('#a98452'))
    p.drawText(QRectF(20, 16, w-40, 20), Qt.AlignmentFlag.AlignLeft, 'U L T R O N   /   NEURAL INTERFACE')
    p.drawText(QRectF(20, 16, w-40, 20), Qt.AlignmentFlag.AlignRight, 'CORE · 01')
    title_y = cy + radius*1.24
    font = QFont('Segoe UI', 22, QFont.Weight.Light)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 9)
    p.setFont(font)
    p.setPen(QColor('#ffe6b9'))
    p.drawText(QRectF(0, title_y, w, 40), Qt.AlignmentFlag.AlignCenter, 'ULTRON')
    state = 'MUTED' if widget.muted else 'SPEAKING' if widget.speaking else widget.state
    p.setFont(QFont('Consolas', 9))
    p.setPen(color(220))
    p.drawText(QRectF(0, title_y+43, w, 22), Qt.AlignmentFlag.AlignCenter, state)
    baseline = min(h-24, title_y+86)
    for i in range(45):
        amp = (3+9*abs(math.sin(i*.7+t*7))) if widget.speaking else 2+2*math.sin(i*.6+t*2)
        if widget.muted:
            amp = 1
        p.setPen(QPen(color(140), 2))
        x = cx+(i-22)*5
        p.drawLine(QPointF(x, baseline-amp), QPointF(x, baseline+amp))
    p.end()
