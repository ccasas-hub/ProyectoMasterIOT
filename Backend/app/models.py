from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy.sql import func
from .database import Base

class Tag(Base):
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, index=True)
    mac = Column(String(17), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    patient_name = Column(String(200), nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

class RssiReading(Base):
    __tablename__ = "rssi_readings"
    id = Column(Integer, primary_key=True, index=True)
    tag_mac = Column(String(17), index=True, nullable=False)
    anchor_id = Column(String(50), nullable=False)
    rssi = Column(Integer, nullable=False)
    rssi_raw = Column(Integer, nullable=False)
    anchor_x = Column(Float, nullable=False)
    anchor_y = Column(Float, nullable=False)
    floor = Column(Integer, default=0, nullable=False)
    timestamp = Column(DateTime, server_default=func.now())

class Position(Base):
    __tablename__ = "positions"
    id = Column(Integer, primary_key=True, index=True)
    tag_mac = Column(String(17), index=True, nullable=False)
    x = Column(Float, nullable=False)
    y = Column(Float, nullable=False)
    floor = Column(Integer, default=0, nullable=False)
    timestamp = Column(DateTime, server_default=func.now())

class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    tag_mac = Column(String(17), index=True, nullable=False)
    alert_type = Column(String(50), nullable=False)
    message = Column(String(500), nullable=True)
    resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
