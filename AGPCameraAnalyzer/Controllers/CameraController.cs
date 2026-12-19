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
    public async Task<IActionResult> GetDashbord(DateTime? countStartTime, int AlertFilterPriority = 0)
    {
        var model = await _cameraRepository.GetDashboardAsync(countStartTime);

        // Today Not Closed Alerts
        var filter = new CameraEvent
        {
            StatusFilter = 0,
            EventTypeFilter = -1,
            EventPriorityFilter = AlertFilterPriority,
            FromDate = countStartTime ?? DateTime.Today,
            ToDate = DateTime.Today.AddDays(1)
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

    [HttpGet]
    public async Task<IActionResult> AlertPersons(int EventID)
    {
        
        var result = await _cameraRepository.GetEventPersonsAsync(EventID);
       
        return Json(new
        {
            success = true,
            data = result
        });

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
