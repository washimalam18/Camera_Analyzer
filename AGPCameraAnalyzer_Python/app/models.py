
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict



# CAMERA CONFIGURATION
class CameraConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    CameraID: int
    CompanyID: int
    SiteID: int

    CameraName: str = "Camera"
    CameraURL: str

    IsEnabled: bool = True

    FrameWidth: int = Field(default=1280, ge=320)
    FrameHeight: int = Field(default=720, ge=240)
    FPS: int = Field(default=15, ge=1, le=60)


    EnableLineCrossing: bool = False
    EnableRestrictedZone: bool = False

    LineConfig: Optional[Any] = None
    RestrictedZones: Optional[Any] = None

# ANALYTICS EVENT
class AnalyticsEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    CameraID: int
    CompanyID: int
    SiteID: int

    TrackID: Optional[int] = None
    EventType: Optional[int] = None
    Direction: Optional[Literal["ENTRY", "EXIT", "RESTRICTED"]] = None
    Timestamp: Optional[datetime] = None
    SnapshotPath: Optional[str] = None

# CAMERA API REQUESTS
class CameraStatusResponse(BaseModel):
    CameraID: int
    CameraName: str
    IsRunning: bool
    IsConnected: bool
    LastFrameTime: Optional[datetime] = None
    ErrorMessage: Optional[str] = None

# PERSON DETECTION RESPONSE
class DetectedPerson(BaseModel):
    TrackID: Optional[int] = None

    X1: int
    Y1: int
    X2: int
    Y2: int

    Confidence: float

    CenterX: Optional[int] = None
    CenterY: Optional[int] = None

class PersonCountResponse(BaseModel):
    CameraID: int
    Count: int
    Timestamp: datetime = Field(default_factory=datetime.now)

# API HEALTH RESPONS
class HealthResponse(BaseModel):
    Status: str = "OK"
    Application: str = "AGP Camera Analyzer API"
    Timestamp: datetime = Field(default_factory=datetime.now)
