using AGPCameraAnalyzer.Models;

namespace AGPCameraAnalyzer.Interfaces
{
    public interface ICameraRepository
    {
        Task<List<Camera>> GetAllAsync();

        Task<Camera?> GetByIdAsync(int cameraID);

        Task<int> SaveAsync(Camera model);

        Task<CameraConfig?> GetByCameraIDAsync(int cameraID);

        Task<int> SaveConfigAsync(CameraConfig model);

        Task<Dashboard> GetDashboardAsync(DateTime? countStartTime);

        Task<List<CameraEvent>> GetCameraEventsAsync(CameraEvent filters);
        Task<List<Person>> GetEventPersonsAsync(int EventID);

        Task<bool> CloseCameraEvents(CameraEvent cameraEvent);
    }
}
