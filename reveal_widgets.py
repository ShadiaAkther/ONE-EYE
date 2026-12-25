"""Small local Qt animations for the ONE EYE result reveal."""
import math
import random

from PySide6.QtCore import Qt,QTimer,QElapsedTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont
from PySide6.QtWidgets import QWidget


class OutcomeBanner(QWidget):
    """Gentle text pop + confetti for success, brief wobble for a wrong guess."""
    def __init__(self,correct,parent=None):
        super().__init__(parent)
        self.correct=correct
        self.setMinimumHeight(125)
        self.setAccessibleName('Congratulations! You recognized yourself!' if correct else
                               "Oops! That wasn't your eye. Nice try!")
        rng=random.Random(43)
        self.pieces=[(rng.random(),rng.random(),rng.uniform(.6,1.3),rng.randrange(5)) for _ in range(55)]
        self.clock=QElapsedTimer();self.clock.start()
        self.timer=QTimer(self);self.timer.timeout.connect(self.advance);self.timer.start(30)

    def advance(self):
        self.update()
        if self.clock.elapsed()>4200: self.timer.stop()

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#e3f1e3' if self.correct else '#fff0db'))
        painter.drawRoundedRect(QRectF(self.rect()),14,14)
        t=min(self.clock.elapsed()/1000,4.2)
        if self.correct and t<4:
            colors=['#ddab50','#5c9b81','#9bb5dc','#d8959e','#8ebd9a']
            for x,y,s,c in self.pieces:
                px=x*self.width()+math.sin(t*2+y*9)*14
                py=(y*self.height()+t*55*s)%(self.height()+25)-12
                painter.save();painter.translate(px,py);painter.rotate((t*85+x*180)*s)
                painter.setBrush(QColor(colors[c]));painter.drawRoundedRect(QRectF(-3,-5,6,10),1,1);painter.restore()
        wobble=math.sin(t*19)*7*max(0,1-t/1.4) if not self.correct else 0
        pop=1+.055*math.sin(min(t/.65,1)*math.pi)
        painter.save();painter.translate(self.width()/2+wobble,self.height()/2)
        painter.scale(pop,pop)
        painter.setPen(QColor('#25523d' if self.correct else '#80502b'))
        font=QFont('Segoe UI',27);font.setBold(True);painter.setFont(font)
        painter.drawText(QRectF(-self.width()/2,-48,self.width(),55),Qt.AlignmentFlag.AlignCenter,
                         'Congratulations!' if self.correct else 'Oops!')
        painter.setFont(QFont('Segoe UI',13))
        painter.drawText(QRectF(-self.width()/2,8,self.width(),35),Qt.AlignmentFlag.AlignCenter,
                         'You recognized yourself!' if self.correct else "That wasn't your eye. Nice try!")
        painter.restore()
