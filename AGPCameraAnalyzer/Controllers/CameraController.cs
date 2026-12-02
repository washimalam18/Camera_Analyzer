using AGPCameraAnalyzer.Interfaces;
using AGPCameraAnalyzer.Models;
using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.AspNetCore.Mvc;

public class CameraController : Controller
{
    private readonly HttpClient _httpClient;
    private readonly ICameraRepository _cameraRepository;
    private readonly IConfiguration _configuration;

    public CameraController(ICameraRepository cameraRepository, IConfiguration configuration, HttpClient httpClient)
    {
        _cameraRepository = cameraRepository;
        _configuration = configuration;
        _httpClient = httpClient;
    }



    public async Task<IActionResult> Index()
    {

        string baseUrl = _configuration["CameraApi:BaseUrl"]!.TrimEnd('/');

        ViewBag.CameraApiBaseUrl = baseUrl;


        var model = await _cameraRepository.GetDashboardAsync(null);

        foreach (var camera in model.Cameras)
        {
            camera.CameraStreamURL = $"{baseUrl}/cameras/{camera.CameraID}/stream";
        }

        return View(model);
    }

    public async Task<IActionResult> CameraList()
    {
        var model = new CameraList
        {
            Cameras = await _cameraRepository.GetAllAsync()
        };

        return View(model);
    }

    public async Task<IActionResult> Manage(int? id)
    {
        Camera model;

        if (id == null || id == 0)
        {
            model = new Camera
            {
                IsEnabled = true,
            };
        }
        else
        {
            var camera = await _cameraRepository.GetByIdAsync(id.Value);

            if (camera == null)
                return NotFound();

            model = camera;
        }

        return View(model);
    }

    [HttpPost]
    [ValidateAntiForgeryToken]
    public async Task<IActionResult> Manage(Camera model)
    {
        if (!ModelState.IsValid)
            return View(model);

        int cameraID = await _cameraRepository.SaveAsync(model);

        await CameraRefreshAsync();

        return RedirectToAction(nameof(CameraList));
    }

    [HttpGet]
    public async Task<IActionResult> ManageConfig(int cameraID)
    {

        var model = await _cameraRepository.GetByCameraIDAsync(cameraID);

        if (model == null)
        {
            
            model = new CameraConfig
            {
                CameraID = cameraID
            };
        }

        if (model.Image == null)
        {
            try
            {
                string baseUrl = _configuration["CameraApi:BaseUrl"]!.TrimEnd('/');
                var response = await _httpClient.GetAsync($"{baseUrl}/cameras/{cameraID}/frame");

                if (response.IsSuccessStatusCode)
                {
                    var imageBytes = await response.Content.ReadAsByteArrayAsync();
                    model.Image = imageBytes;
                }
                else
                {
                    Console.WriteLine($"Failed to fetch camera frame: {response.StatusCode}");
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine($"Camera refresh failed: {ex.Message}");
            }
        }

        return View(model);
    }

    [HttpPost]
    public async Task<IActionResult> ManageConfig(CameraConfig model)
    {
        if (!ModelState.IsValid)
            return View(model);

        if (model.ImageFile != null && model.ImageFile.Length > 0)
        {
            using var ms = new MemoryStream();

            await model.ImageFile.CopyToAsync(ms);

            model.Image = ms.ToArray();
        }
        else if (!string.IsNullOrEmpty(model.ImageBase64))
        {
            model.Image = Convert.FromBase64String(model.ImageBase64);
        }


        await _cameraRepository.SaveConfigAsync(model);


        await CameraRefreshAsync();

        return RedirectToAction(nameof(CameraList));
    }

    [HttpGet]
    public async Task<IActionResult> ZoneConfig(int cameraID, string zoneID)
    {
        var config = await _cameraRepository.GetByCameraIDAsync(cameraID);
        if (config == null) return NotFound();

        ViewBag.ZoneID = zoneID; 
        return View(new CameraZoneAlert
        {
            CameraID = cameraID,
            CameraName = config.CameraName,
            RestrictedZoneConfig = config.RestrictedZoneConfig
        });
    }

    [HttpPost]
    public async Task<IActionResult> ZoneConfig(CameraZoneAlert model)
    {
        if (string.IsNullOrWhiteSpace(model.RestrictedZoneConfig))
        {
            ModelState.AddModelError(nameof(model.RestrictedZoneConfig), "Save the camera configuration and draw at least one zone first.");
            return View(model);
        }

        try
        {
            using var json = System.Text.Json.JsonDocument.Parse(model.RestrictedZoneConfig);
            if (!json.RootElement.TryGetProperty("zones", out var zones) || zones.ValueKind != System.Text.Json.JsonValueKind.Array)
                throw new System.Text.Json.JsonException("Zone list is missing.");
        }
        catch (System.Text.Json.JsonException)
        {
            ModelState.AddModelError(nameof(model.RestrictedZoneConfig), "Zone rules are invalid. Reload the page and try again.");
            return View(model);
        }

        var config = await _cameraRepository.GetByCameraIDAsync(model.CameraID);
        if (config == null) return NotFound();

        config.RestrictedZoneConfig = model.RestrictedZoneConfig;
        await _cameraRepository.SaveConfigAsync(config);

        return RedirectToAction("ManageConfig", "Camera", new { model.CameraID });
    }



    [HttpGet]
    public async Task<IActionResult> GetDashbord(DateTime? countStartTime)
    {
        var model = await _cameraRepository.GetDashboardAsync(countStartTime);

        // Today Not Closed Alerts
        var filter = new CameraEvent
        {
            StatusFilter = 0,
            EventTypeFilter = -1,
            EventPriorityFilter = 0,
            FromDate = countStartTime?.Date ?? DateTime.Today,
            ToDate = DateTime.Today
        };

        model.RecentAlerts = await LoadAlertResults(filter);

        return Ok(model);
    }

    [HttpGet]
    public async Task<IActionResult> Alert([FromQuery] CameraEvent filters)
    {
        string baseUrl = _configuration["CameraApi:BaseUrl"]!.TrimEnd('/');
        ViewBag.CameraApiBaseUrl = baseUrl;

        var result = await LoadAlertResults(filters);

        ViewBag.Filters = filters;
        ViewBag.SelectedEventID = filters.CameraEventID;

        return View(result);
    }

    private async Task<List<CameraEvent>> LoadAlertResults(CameraEvent filters)
    {
        var result = await _cameraRepository.GetCameraEventsAsync(filters);

        return result ?? new List<CameraEvent>();
    }

    [HttpPost]
    [ValidateAntiForgeryToken]
    public async Task<IActionResult> FilterAlerts(CameraEvent filters)
    {
        ViewBag.CameraApiBaseUrl = _configuration["CameraApi:BaseUrl"]!.TrimEnd('/');
        var result = await LoadAlertResults(filters);

        ViewBag.Filters = filters;

        return View("Alert", result);
    }


    [HttpPost]
    [ValidateAntiForgeryToken]
    public async Task<IActionResult> AlertClose(int cameraEventID, string? remark, CameraEvent filters)
    {
        filters.CameraEventID = cameraEventID;
        filters.ClosedRemark = remark;
        await _cameraRepository.CloseCameraEvents(filters);

        return RedirectToAction(nameof(Alert), new
        {
            Status = filters.StatusFilter,
            EventTypeFilter = filters.EventTypeFilter,
            EventPriorityFilter = filters.EventPriorityFilter,
            FromDate = filters.FromDate?.ToString("yyyy-MM-dd"),
            ToDate = filters.ToDate?.ToString("yyyy-MM-dd")
        });
    }


    private async Task CameraRefreshAsync()
    {
        try
        {
            var baseUrl = _configuration["CameraApi:BaseUrl"]!.TrimEnd('/');
            using var response = await _httpClient.GetAsync($"{baseUrl}/cameras/refresh");
            response.EnsureSuccessStatusCode();
        }
        catch (Exception ex)
        {
            Console.WriteLine($"Camera refresh failed: {ex.Message}");
        }
    }

}
