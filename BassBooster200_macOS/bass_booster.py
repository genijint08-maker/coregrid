#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bass Booster 200 — macOS/Linux/Windows (PyQt6, адаптивный) v4.007"""
import sys, os, math, webbrowser, numpy as np, sounddevice as sd
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QSlider, QPushButton, QStackedWidget, QSystemTrayIcon,
    QMenu, QStyle, QFileDialog, QFrame, QTabBar, QScrollArea, QSizePolicy)
from PyQt6.QtCore import Qt, QSettings, QTimer, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QRadialGradient,
    QLinearGradient, QFont, QPixmap, QIcon)

def resource_path(name):
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)

def load_app_icon():
    """Кроссплатформенная иконка: пробуем png / icns / ico"""
    for n in ("icon.png", "icon.icns", "icon.ico"):
        try:
            ic = QIcon(resource_path(n))
            if not ic.isNull():
                return ic
        except Exception:
            pass
    return QIcon()

C_ACCENT1 = QColor("#E94560"); C_ACCENT2 = QColor("#00B4D8"); C_GREEN = QColor("#34C759")

# ---------- АУДИО (аналог BoosterService.kt) ----------
class AudioProcessor:
    def __init__(self):
        self.sample_rate=44100; self.block_size=1024; self.channels=2
        self.enabled=False; self.loud=0; self.bass=500; self.virt=0
        self.eq=[0,0,0,0,0]; self.eq_freqs=[60,230,910,4000,14000]
    def process(self, audio):
        if not self.enabled or audio is None: return audio
        out=audio.astype(np.float64).copy()
        for f,g in zip(self.eq_freqs,self.eq):
            if abs(g)>10: out=self._eq(out,f,g/1000.0)
        if self.bass>10: out=self._bass(out,self.bass/50.0)
        if self.virt>10: out=self._virt(out,self.virt/1000.0)
        gain_mdb=max(0,min(6000,self.loud*30))
        out=out*(10**(gain_mdb/20000.0))
        return np.clip(out,-1.0,1.0).astype(np.float32)
    def _eq(self,a,freq,g):
        k=10**(g/20.0); fft=np.fft.rfft(a,axis=0)
        fr=np.fft.rfftfreq(a.shape[0],1.0/self.sample_rate); bw=freq*0.5
        for i,f in enumerate(fr):
            if freq-bw<=f<=freq+bw: fft[i]*=k**(1-abs(f-freq)/bw)
        return np.fft.irfft(fft,n=a.shape[0],axis=0)
    def _bass(self,a,b):
        k=10**(b/20.0); fft=np.fft.rfft(a,axis=0)
        fr=np.fft.rfftfreq(a.shape[0],1.0/self.sample_rate)
        for i,f in enumerate(fr):
            if f<200: fft[i]*=k*(1-f/200)+1
        return np.fft.irfft(fft,n=a.shape[0],axis=0)
    def _virt(self,a,s):
        if a.ndim==1 or a.shape[1]<2: return a
        d=int(0.0008*self.sample_rate)
        if a.shape[0]>d:
            l=a[:,0].copy(); r=a[:,1].copy()
            a[d:,0]=l[d:]*(1-s)+r[:-d]*s; a[d:,1]=r[d:]*(1-s)+l[:-d]*s
        return a

# ---------- КОРНЕВОЙ ВИДЖЕТ (фон/живые/оверлей) ----------
class RootWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.pixmap=None; self.live_mode="off"; self.phase=0.0
        self._t=QTimer(self); self._t.timeout.connect(self._tick); self._t.start(50)
    def _tick(self):
        if self.live_mode in ("pulse","drift"):
            self.phase=(self.phase+0.02)%1.0; self.update()
    def set_photo(self,pix): self.pixmap=pix; self.update()
    def set_live(self,m): self.live_mode=m; self.update()
    def paintEvent(self,e):
        p=QPainter(self); w,h=self.width(),self.height()
        if self.pixmap and not self.pixmap.isNull():
            sc=self.pixmap.scaled(w,h,Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((w-sc.width())//2,(h-sc.height())//2,sc)
        else:
            g=QLinearGradient(0,0,0,h)
            g.setColorAt(0,QColor("#0F0C29")); g.setColorAt(0.5,QColor("#302B63")); g.setColorAt(1,QColor("#24243E"))
            p.fillRect(0,0,w,h,QBrush(g))
        if self.live_mode in ("pulse","drift"):
            ang=self.phase*2*math.pi; cx,cy=w/2,h/2; md=max(w,h)
            if self.live_mode=="pulse":
                r=(0.35+0.65*(0.5+0.5*math.sin(ang)))*md
                gr=QRadialGradient(cx,cy,r)
                gr.setColorAt(0,QColor(255,46,99,140)); gr.setColorAt(0.6,QColor(0,180,216,77)); gr.setColorAt(1,QColor(0,0,0,0))
                p.setBrush(QBrush(gr)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(QPointF(cx,cy),r,r)
            else:
                rad=md*0.45
                for c,x,y in [(QColor(233,69,96,128),cx+w*0.30*math.sin(ang),cy+h*0.20*math.cos(ang*0.7)),
                              (QColor(0,180,216,128),cx+w*0.35*math.cos(ang*0.8),cy+h*0.30*math.sin(ang)),
                              (QColor(155,93,229,128),cx+w*0.25*math.sin(ang*1.1+2),cy+h*0.25*math.cos(ang*0.9))]:
                    gr=QRadialGradient(x,y,rad); gr.setColorAt(0,c); gr.setColorAt(1,QColor(0,0,0,0))
                    p.setBrush(QBrush(gr)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(QPointF(x,y),rad,rad)
        p.fillRect(0,0,w,h,QColor(0,0,0,115))

# ---------- КРУГОВОЙ РЕГУЛЯТОР ----------
class VolumeWheel(QWidget):
    valueChanged=pyqtSignal(float)
    def __init__(self,parent=None):
        super().__init__(parent); self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMinimumSize(180,180); self._value=0.0; self._drag=False; self._ly=0
    def value(self): return self._value
    def setValue(self,v):
        v=max(0.0,min(200.0,v))
        if abs(v-self._value)>0.1: self._value=v; self.valueChanged.emit(v); self.update()
    def paintEvent(self,e):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s=min(self.width(),self.height()); cx,cy=self.width()/2,self.height()/2
        r=s/2-s*0.10; st=s*0.085
        p.setPen(QPen(QColor(255,255,255,38),st,cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx-r,cy-r,r*2,r*2),225*16,270*16)
        p.setPen(QPen(C_ACCENT1,st,cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx-r,cy-r,r*2,r*2),225*16,int(270*(self._value/200.0)*16))
        p.setPen(QPen(Qt.GlobalColor.white)); p.setFont(QFont("Arial",max(10,int(s*0.20)),QFont.Weight.Bold))
        p.drawText(QRectF(0,cy-s*0.18,self.width(),s*0.25),Qt.AlignmentFlag.AlignCenter,f"{int(self._value)}%")
        p.setFont(QFont("Arial",max(8,int(s*0.05)))); p.setPen(QPen(QColor(255,255,255,128)))
        p.drawText(QRectF(0,cy+s*0.05,self.width(),s*0.12),Qt.AlignmentFlag.AlignCenter,"крути вверх / вниз")
    def mousePressEvent(self,e): self._drag=True; self._ly=e.position().y()
    def mouseMoveEvent(self,e):
        if self._drag: self.setValue(self._value+(self._ly-e.position().y())*0.6); self._ly=e.position().y()
    def mouseReleaseEvent(self,e): self._drag=False
    def wheelEvent(self,e): self.setValue(self._value+(5 if e.angleDelta().y()>0 else -5))

# ---------- ХЕЛПЕРЫ ----------
def make_header(emoji,title,sub):
    w=QWidget(); l=QVBoxLayout(w); l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.setSpacing(4)
    e=QLabel(emoji); e.setFont(QFont("Arial",40)); e.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(e)
    t=QLabel(title); t.setFont(QFont("Arial",22,QFont.Weight.Bold)); t.setStyleSheet("color:white;"); t.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(t)
    s=QLabel(sub); s.setStyleSheet("color:rgba(255,255,255,0.6);font-size:13px;"); s.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(s)
    l.addSpacing(16); return w
def make_panel(c):
    f=QFrame(); f.setStyleSheet("background:rgba(0,0,0,0.35);border-radius:22px;")
    l=QVBoxLayout(f); l.setContentsMargins(20,20,20,20); l.addWidget(c); return f
def slider_style(c):
    return f"""QSlider::groove:horizontal{{border:1px solid #555;height:8px;background:rgba(255,255,255,0.1);border-radius:4px;}}
        QSlider::handle:horizontal{{background:{c.name()};border:2px solid #fff;width:20px;margin:-6px 0;border-radius:10px;}}"""
def btn_style(c,h=48):
    col=c.name() if c.alpha()>100 else "rgba(255,255,255,0.12)"
    return f"""QPushButton{{background:{col};border:none;border-radius:14px;color:white;font-weight:bold;min-height:{h}px;}}
        QPushButton:hover{{opacity:0.85;}}"""

# ---------- ВКЛАДКИ ----------
class VolumeTab(QWidget):
    def __init__(self,proc,st,parent=None):
        super().__init__(parent); self.proc=proc; self.st=st
        l=QVBoxLayout(self); l.setContentsMargins(16,12,16,16); l.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignCenter)
        l.addWidget(make_header("🔊","Усилитель громкости","До 200%"))
        inner=QWidget(); il=QVBoxLayout(inner); il.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wheel=VolumeWheel(); self.wheel.setValue(st.value("volume",0,type=int)); self.wheel.valueChanged.connect(self._on)
        self.wheel.setMaximumHeight(340); il.addWidget(self.wheel,alignment=Qt.AlignmentFlag.AlignCenter); il.addSpacing(16)
        self.slider=QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0,200); self.slider.setValue(int(self.wheel.value()))
        self.slider.setStyleSheet(slider_style(C_ACCENT1)); self.slider.valueChanged.connect(lambda v:self.wheel.setValue(v)); il.addWidget(self.slider); il.addSpacing(16)
        for row in [(50,150),(100,200)]:
            rl=QHBoxLayout()
            for val in row:
                b=QPushButton(f"{val}%"); b.setStyleSheet(btn_style(C_ACCENT1 if val==int(self.wheel.value()) else QColor(255,255,255,30)))
                b.clicked.connect(lambda _,v=val:self.wheel.setValue(v)); rl.addWidget(b)
            il.addLayout(rl)
        l.addWidget(make_panel(inner)); l.addStretch()
    def _on(self,v):
        self.proc.loud=int(v); self.st.setValue("volume",int(v))
        self.slider.blockSignals(True); self.slider.setValue(int(v)); self.slider.blockSignals(False)

class BassTab(QWidget):
    def __init__(self,proc,st,parent=None):
        super().__init__(parent); self.proc=proc; self.st=st
        l=QVBoxLayout(self); l.setContentsMargins(16,12,16,16); l.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignCenter)
        l.addWidget(make_header("🔴","Усилитель басов","Низкие частоты"))
        inner=QWidget(); il=QVBoxLayout(inner); il.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label=QLabel(); self.label.setFont(QFont("Arial",54,QFont.Weight.Bold)); self.label.setStyleSheet("color:white;"); self.label.setAlignment(Qt.AlignmentFlag.AlignCenter); il.addWidget(self.label); il.addSpacing(16)
        self.slider=QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0,1000); self.slider.setValue(st.value("bass",500,type=int))
        self.slider.setStyleSheet(slider_style(C_ACCENT1)); self.slider.valueChanged.connect(self._on); il.addWidget(self.slider)
        l.addWidget(make_panel(inner)); l.addStretch(); self._on(self.slider.value())
    def _on(self,v): self.proc.bass=v; self.st.setValue("bass",v); self.label.setText(str(v))

class EqTab(QWidget):
    PRESETS={"Обычный":[0,0,0,0,0],"Рок":[400,200,0,200,400],"Поп":[300,200,-100,200,300],
             "Джаз":[200,100,0,100,200],"Классика":[300,200,0,-100,-200],"Электро":[500,200,-200,200,500]}
    FREQS=["60Hz","230Hz","910Hz","4kHz","14kHz"]
    def __init__(self,proc,st,parent=None):
        super().__init__(parent); self.proc=proc; self.st=st
        l=QVBoxLayout(self); l.setContentsMargins(16,12,16,16); l.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignCenter)
        l.addWidget(make_header("🎚","Эквалайзер","5 полос"))
        inner=QWidget(); il=QVBoxLayout(inner); self.sliders=[]
        for i,f in enumerate(self.FREQS):
            row=QHBoxLayout(); lbl=QLabel(f); lbl.setStyleSheet("color:rgba(255,255,255,0.7);font-size:12px;"); lbl.setFixedWidth(56); row.addWidget(lbl)
            s=QSlider(Qt.Orientation.Horizontal); s.setRange(-1500,1500); s.setValue(st.value(f"eq{i}",0,type=int)); s.setStyleSheet(slider_style(C_ACCENT2))
            s.valueChanged.connect(lambda v,idx=i:self._on(idx,v)); row.addWidget(s); self.sliders.append(s)
            vl=QLabel(); vl.setStyleSheet("color:white;font-size:12px;"); vl.setFixedWidth(36); vl.setAlignment(Qt.AlignmentFlag.AlignRight); row.addWidget(vl); s._vl=vl; il.addLayout(row)
        il.addSpacing(16); pw=QWidget(); pl=QHBoxLayout(pw); pl.setSpacing(8)
        for name,vals in self.PRESETS.items():
            b=QPushButton(name); b.setStyleSheet(btn_style(C_GREEN if name=="Обычный" else QColor(255,255,255,30),40))
            b.clicked.connect(lambda _,v=vals:self._pre(v)); pl.addWidget(b)
        sa=QScrollArea(); sa.setWidget(pw); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); sa.setStyleSheet("background:transparent;border:none;"); il.addWidget(sa)
        l.addWidget(make_panel(inner)); l.addStretch()
        for i in range(5): self._on(i,self.sliders[i].value())
    def _on(self,i,v): self.proc.eq[i]=v; self.st.setValue(f"eq{i}",v); self.sliders[i]._vl.setText(str(int(v/100)))
    def _pre(self,vals):
        for i,v in enumerate(vals): self.sliders[i].setValue(v)

class VirtTab(QWidget):
    def __init__(self,proc,st,parent=None):
        super().__init__(parent); self.proc=proc; self.st=st
        l=QVBoxLayout(self); l.setContentsMargins(16,12,16,16); l.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignCenter)
        l.addWidget(make_header("🎧","Объёмный звук","Эффект пространства"))
        inner=QWidget(); il=QVBoxLayout(inner); il.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label=QLabel(); self.label.setFont(QFont("Arial",54,QFont.Weight.Bold)); self.label.setStyleSheet("color:white;"); self.label.setAlignment(Qt.AlignmentFlag.AlignCenter); il.addWidget(self.label); il.addSpacing(16)
        self.slider=QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0,1000); self.slider.setValue(st.value("virt",0,type=int))
        self.slider.setStyleSheet(slider_style(C_ACCENT2)); self.slider.valueChanged.connect(self._on); il.addWidget(self.slider)
        l.addWidget(make_panel(inner)); l.addStretch(); self._on(self.slider.value())
    def _on(self,v): self.proc.virt=v; self.st.setValue("virt",v); self.label.setText(str(v))

class BackgroundTab(QWidget):
    def __init__(self, st, on_reset, on_live, parent=None):
        super().__init__(parent)
        self.st = st
        self.cur = st.value("live", "off")
        l = QVBoxLayout(self)
        l.setContentsMargins(16, 12, 16, 16)
        l.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignCenter)
        l.addWidget(make_header("🌌", "Фон приложения", "Живые обои"))
        p1 = QWidget(); p1l = QVBoxLayout(p1); p1l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t1 = QLabel("Живой фон (цикл 5 сек)"); t1.setStyleSheet("color:white;font-weight:bold;font-size:16px;"); t1.setAlignment(Qt.AlignmentFlag.AlignCenter); p1l.addWidget(t1)
        t2 = QLabel("Анимация на весь экран"); t2.setStyleSheet("color:rgba(255,255,255,0.6);font-size:12px;"); t2.setAlignment(Qt.AlignmentFlag.AlignCenter); p1l.addWidget(t2); p1l.addSpacing(12)
        r1 = QHBoxLayout()
        for label, mode in [("Выкл", "off"), ("🌊 Пульс", "pulse"), ("🌀 Дрейф", "drift")]:
            b = QPushButton(label); b.setFixedHeight(48); b.setFixedWidth(110)
            b.setStyleSheet(btn_style(C_ACCENT2 if mode == self.cur else QColor(255, 255, 255, 30)))
            b.clicked.connect(lambda _, m=mode: self._live(m, on_live)); r1.addWidget(b)
        p1l.addLayout(r1); l.addWidget(make_panel(p1)); l.addSpacing(16)
        br = QPushButton("↺ Сбросить фон"); br.setStyleSheet(btn_style(QColor(255, 255, 255, 30))); br.clicked.connect(on_reset); l.addWidget(br)
        l.addStretch()
    def _live(self, m, on_live):
        self.cur = m; on_live(m); self.st.setValue("live", m)

# ---------- ГЛАВНОЕ ОКНО ----------
class MainWindow(QMainWindow):
    VERSION="4.007"
    def __init__(self):
        super().__init__(); self.proc=AudioProcessor(); self.stream=None
        self.st=QSettings("CoreGrid","BassBooster200"); self._base_h=800; self._res=False
        self.init_ui(); self.setup_tray()
    def init_ui(self):
        self.setWindowTitle(f"Bass Booster 200 — Core Grid v{self.VERSION}")
        scr=QApplication.primaryScreen().availableGeometry()
        self.resize(max(480,int(scr.width()*0.55)),max(720,int(scr.height()*0.85)))
        self.setMinimumSize(420,640); self._base_h=self.height()
        ic=load_app_icon()
        if not ic.isNull(): self.setWindowIcon(ic)
        self.central=RootWidget()
        self.setCentralWidget(self.central)
        layout=QVBoxLayout(self.central); layout.setContentsMargins(0,0,0,0); layout.setSpacing(0)
        top=QFrame(); top.setStyleSheet("background:rgba(0,0,0,0.3);"); top.setContentsMargins(16,12,16,12)
        tl=QVBoxLayout(top); tl.setSpacing(8)
        row1=QHBoxLayout(); title=QLabel("Bass Booster 200"); title.setFont(QFont("Arial",20,QFont.Weight.Bold)); title.setStyleSheet("color:white;"); row1.addWidget(title); row1.addStretch()
        vk=QPushButton("VK"); vk.setFixedHeight(32); vk.setStyleSheet("QPushButton{background:#0077FF;border:none;border-radius:14px;color:white;font-size:12px;font-weight:bold;padding:0 12px;}"); vk.clicked.connect(lambda: webbrowser.open("https://vk.com/club244393931")); row1.addWidget(vk)
        tl.addLayout(row1)
        ver=QLabel(f"v{self.VERSION}"); ver.setStyleSheet("color:rgba(255,255,255,0.5);font-size:12px;"); tl.addWidget(ver,alignment=Qt.AlignmentFlag.AlignCenter); tl.addSpacing(4)
        self.toggle_btn=QPushButton("ВЫКЛ"); self.toggle_btn.setFixedHeight(40); self.toggle_btn.setFixedWidth(100); self.toggle_btn.setStyleSheet(self._tstyle(False)); self.toggle_btn.clicked.connect(self.toggle_enabled); tl.addWidget(self.toggle_btn,alignment=Qt.AlignmentFlag.AlignCenter)
        self.status_lbl=QLabel("Выключено"); self.status_lbl.setStyleSheet("color:gray;font-size:14px;font-weight:bold;"); self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter); tl.addWidget(self.status_lbl)
        layout.addWidget(top)
        self.stack=QStackedWidget(); self.stack.setStyleSheet("background:transparent;")
        tabs=[VolumeTab(self.proc,self.st),BassTab(self.proc,self.st),EqTab(self.proc,self.st),
              VirtTab(self.proc,self.st),BackgroundTab(self.st,self.reset_background,self.set_live_mode)]
        for t in tabs:
            sa=QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(t); sa.setStyleSheet("QScrollArea{background:transparent;border:none;}"); self.stack.addWidget(sa)
        layout.addWidget(self.stack,1)
        self.tab_bar=QTabBar(); self.tab_bar.setDrawBase(False)
        self.tab_bar.setStyleSheet("QTabBar{background:rgba(26,22,48,0.95);border:none;}QTabBar::tab{background:transparent;color:rgba(255,255,255,0.5);padding:10px 4px;border-radius:0;margin:0;min-width:60px;}QTabBar::tab:selected{background:rgba(255,255,255,0.1);color:white;}")
        for tb in ["🔊\nГромкость","🔴\nБас","🎚\nЭквалайзер","🎧\nОбъём","🌌\nФон"]: self.tab_bar.addTab(tb)
        self.tab_bar.currentChanged.connect(self.stack.setCurrentIndex); layout.addWidget(self.tab_bar)
        self.load_background()
    def _tstyle(self,on):
        return "QPushButton{background:#34C759;border:none;border-radius:20px;color:white;font-size:14px;font-weight:bold;}" if on else "QPushButton{background:gray;border:none;border-radius:20px;color:white;font-size:14px;font-weight:bold;}"
    def toggle_enabled(self):
        self.proc.enabled=not self.proc.enabled; on=self.proc.enabled
        self.toggle_btn.setText("ВКЛ" if on else "ВЫКЛ"); self.toggle_btn.setStyleSheet(self._tstyle(on))
        self.status_lbl.setText("Включено" if on else "Выключено"); self.status_lbl.setStyleSheet(f"color:{'#34C759' if on else 'gray'};font-size:14px;font-weight:bold;")
        self.st.setValue("enabled",on); self.start_audio() if on else self.stop_audio()
    def start_audio(self):
        try:
            self.stream=sd.Stream(samplerate=self.proc.sample_rate,blocksize=self.proc.block_size,channels=self.proc.channels,dtype='float32',callback=self.audio_callback); self.stream.start()
        except Exception as e: self.status_lbl.setText(f"Ошибка: {e}")
    def stop_audio(self):
        if self.stream: self.stream.stop(); self.stream.close(); self.stream=None
    def audio_callback(self,indata,outdata,frames,time,status):
        outdata[:]=self.proc.process(indata) if self.proc.process(indata) is not None else indata
    def reset_background(self):
        self.central.set_photo(None); self.st.remove("bg_path"); self.st.setValue("live","off"); self.central.set_live("off")
    def set_live_mode(self,mode): self.central.set_live(mode)
    def load_background(self):
        live=self.st.value("live","off")
        if live in ("pulse","drift"): self.central.set_live(live)
        if self.st.value("enabled",False,type=bool):
            self.proc.enabled=True; self.toggle_btn.setText("ВКЛ"); self.toggle_btn.setStyleSheet(self._tstyle(True))
            self.status_lbl.setText("Включено"); self.status_lbl.setStyleSheet("color:#34C759;font-size:14px;font-weight:bold;"); self.start_audio()
    def setup_tray(self):
        ic=load_app_icon()
        self.tray=QSystemTrayIcon(ic if not ic.isNull() else self.style().standardIcon(QStyle.StandardPixmap.SP_MediaVolume),self)
        m=QMenu(); m.addAction("Показать",self.show); m.addAction("ВКЛ/ВЫКЛ",self.toggle_enabled); m.addAction("Выход",QApplication.quit)
        self.tray.setContextMenu(m); self.tray.activated.connect(lambda r: self.show() if r==QSystemTrayIcon.ActivationReason.DoubleClick else None); self.tray.show()
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if not self._res:
            self._res=True; k=self.height()/self._base_h; QApplication.instance().setFont(QFont("Arial",max(9,int(13*k)))); self._res=False
    def closeEvent(self,e): self.stop_audio(); e.accept()

if __name__=="__main__":
    app=QApplication(sys.argv); app.setApplicationName("Bass Booster 200"); app.setOrganizationName("Core Grid")
    w=MainWindow(); w.show(); sys.exit(app.exec())
