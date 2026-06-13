from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import List
from pydantic import BaseModel
from .database import get_db
from .models import Tag, RssiReading, Position, Alert

router = APIRouter()

# ── Schemas ──────────────────────────────────────────────────
class TagCreate(BaseModel):
    mac: str
    name: str
    patient_name: str | None = None

class TagResponse(BaseModel):
    id: int
    mac: str
    name: str
    patient_name: str | None
    active: bool

    class Config:
        from_attributes = True

class PositionResponse(BaseModel):
    tag_mac: str
    x: float
    y: float
    timestamp: str

    class Config:
        from_attributes = True

# ── Tags ─────────────────────────────────────────────────────

@router.get("/tags", response_model=List[TagResponse])
def get_tags(db: Session = Depends(get_db)):
    """Devuelve todos los tags registrados (activos e inactivos)"""
    return db.query(Tag).all()

@router.get("/tags/active", response_model=List[TagResponse])
def get_active_tags(db: Session = Depends(get_db)):
    """Devuelve solo los tags activos — usado por los anchors al arrancar"""
    return db.query(Tag).filter(Tag.active == True).all()

@router.post("/tags", response_model=TagResponse)
def create_tag(tag: TagCreate, db: Session = Depends(get_db)):
    """Registra un nuevo tag con su MAC y nombre de paciente"""
    existing = db.query(Tag).filter(Tag.mac == tag.mac.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="MAC ya registrada")
    new_tag = Tag(
        mac=tag.mac.lower(),
        name=tag.name,
        patient_name=tag.patient_name
    )
    db.add(new_tag)
    db.commit()
    db.refresh(new_tag)
    return new_tag

@router.delete("/tags/{mac}")
def deactivate_tag(mac: str, db: Session = Depends(get_db)):
    """Desactiva un tag (alta del paciente)"""
    tag = db.query(Tag).filter(Tag.mac == mac.lower()).first()
    if not tag:
        raise HTTPException(status_code=404, detail="Tag no encontrado")
    tag.active = False
    db.commit()
    return {"mensaje": f"Tag {mac} desactivado correctamente"}

@router.get("/positions/latest")
def get_latest_positions(db: Session = Depends(get_db)):
    """Devuelve la última posición de cada tag activo"""
    tags = db.query(Tag).filter(Tag.active == True).all()
    result = []
    for tag in tags:
        pos = db.query(Position).filter(
            Position.tag_mac == tag.mac
        ).order_by(desc(Position.timestamp)).first()
        if pos:
            result.append({
                "tag_mac": tag.mac,
                "tag_name": tag.name,
                "x": pos.x,
                "y": pos.y,
                "floor": pos.floor,
                "timestamp": str(pos.timestamp)
            })
    return result


# ── Posiciones ───────────────────────────────────────────────

@router.get("/positions/{mac}")
def get_position(mac: str, db: Session = Depends(get_db)):
    """Devuelve la última posición conocida de un tag"""
    pos = db.query(Position).filter(
        Position.tag_mac == mac.lower()
    ).order_by(desc(Position.timestamp)).first()
    if not pos:
        raise HTTPException(status_code=404, detail="Sin posición registrada")
    return {
        "tag_mac": pos.tag_mac,
        "x": pos.x,
        "y": pos.y,
        "floor": pos.floor,
        "timestamp": str(pos.timestamp)
    }

@router.get("/positions/{mac}/history")
def get_position_history(mac: str, limit: int = 100, db: Session = Depends(get_db)):
    """Devuelve el historial de posiciones de un tag"""
    positions = db.query(Position).filter(
        Position.tag_mac == mac.lower()
    ).order_by(desc(Position.timestamp)).limit(limit).all()
    return [{"x": p.x, "y": p.y, "floor": p.floor, "timestamp": str(p.timestamp)} for p in positions]

# ── Alertas ──────────────────────────────────────────────────
@router.get("/alerts")
def get_alerts(db: Session = Depends(get_db)):
    """Devuelve todas las alertas activas sin resolver"""
    alerts = db.query(Alert).filter(Alert.resolved == False).all()
    return alerts

@router.put("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: int, db: Session = Depends(get_db)):
    """Marca una alerta como resuelta"""
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    alert.resolved = True
    db.commit()
    return {"mensaje": f"Alerta {alert_id} resuelta"}
