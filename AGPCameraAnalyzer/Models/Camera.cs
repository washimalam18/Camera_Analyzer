using Microsoft.AspNetCore.Identity;

namespace AGPCameraAnalyzer.Models
{
    public class Dashboard
    {
        public int TotalEntry { get; set; }
        public int TotalExit { get; set; }
        public int TotalAlerts { get; set; }

        public List<Camera> Cameras { get; set; } = new();
        public List<CameraEvent> RecentAlerts { get; set; } = new();
    }

    public class Camera
    {
        public int CameraID { get; set; } = 0;
        public string? CameraName { get; set; }
        public string? CameraURL { get; set; }
        public string? CameraStreamURL { get; set; }
        public bool IsEnabled { get; set; }

    }

    public class CameraList
    {
        public List<Camera> Cameras { get; set; } = new();
    }

    public class CameraConfig
    {
        public int CameraID { get; set; }
        public int CameraConfigID { get; set; }
        public string? CameraName { get; set; }


        public bool EnableFaceRecognition { get; set; }
        public bool EnableLineCrossing { get; set; }
        public bool EnableRestrictedZone { get; set; }


        public IFormFile? ImageFile { get; set; }
        public byte[]? Image { get; set; }
        public string? ImageBase64 { get; set; }

        public string? LineConfig { get; set; }
        public string? RestrictedZoneConfig { get; set; }
      
    }

    public class CameraZoneAlert
    {
        public int CameraID { get; set; }
        public string? CameraName { get; set; }
        public string? RestrictedZoneConfig { get; set; }
    }

    public class CameraEvent
    {
        public int CameraEventID { get; set; }
        public int? CameraID { get; set; } 
        public string? CameraName { get; set; }
        public int EventType { get; set; }
        public string? ImageURL { get; set; }
        public DateTime? CreatedOn { get; set; }
        public int EventPriority { get; set; }
        public DateTime? ClosedOn { get; set; }
        public int? ClosedBy { get; set; }
        public string? ClosedRemark { get; set; }

   

        // Search filters
        public DateTime? FromDate { get; set; }
        public DateTime? ToDate { get; set; }
        public int StatusFilter { get; set; } = -1;
        public int EventTypeFilter { get; set; } = -1;
        public int EventPriorityFilter { get; set; } = 0;

    }

    public class Person
    {
        public int FaceID { get; set; }
        public int FaceType { get; set; }
        public string? Name { get; set; }
        public string? Type { get; set; }
    }
}
