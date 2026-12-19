using AGPCameraAnalyzer.Data;
using AGPCameraAnalyzer.Models;
using Dapper;
using AGPCameraAnalyzer.Interfaces;
using System.Data;

namespace AGPCameraAnalyzer.Data
{
    public class CameraRepository : ICameraRepository
    {
        private readonly DbConnectionFactory _factory;

        public CameraRepository(DbConnectionFactory factory)
        {
            _factory = factory;
        }

        // GET ALL CAMERAS
        public async Task<List<Camera>> GetAllAsync()
        {
            try
            {
                using var conn = _factory.CreateConnection();

                var dp = new DynamicParameters();

                dp.Add("@CompanyID", 1);
                dp.Add("@SiteID", 1);

                var list = await conn.QueryAsync<Camera>("Camera_GetAll", dp, commandType: CommandType.StoredProcedure);

                return list.ToList();
            }
            catch
            {
                throw;
            }
        }

        // GET CAMERA BY ID
        public async Task<Camera?> GetByIdAsync(int cameraID)
        {
            try
            {
                var dp = new DynamicParameters();

                dp.Add("@CameraID", cameraID);

                using var conn = _factory.CreateConnection();

                return await conn.QueryFirstOrDefaultAsync<Camera>(
                    "Camera_GetByID",
                    dp,
                    commandType: CommandType.StoredProcedure
                );
            }
            catch
            {
                throw;
            }
        }

        // INSERT / UPDATE CAMERA
        public async Task<int> SaveAsync(Camera model)
        {
            var dp = new DynamicParameters();

            dp.Add("@CameraID", model.CameraID);
            dp.Add("@CameraName", model.CameraName);
        
            dp.Add("@CameraURL", model.CameraURL);
            dp.Add("@IsEnabled", model.IsEnabled);

            dp.Add("@CreatedBy", 1);
            dp.Add("@CompanyID", 1);
            dp.Add("@SiteID", 1);

            using var conn = _factory.CreateConnection();

            return await conn.QuerySingleAsync<int>("Camera_Save",
                dp,
                commandType: CommandType.StoredProcedure
            );
        }


        // GET BY CAMERA ID
        public async Task<CameraConfig?> GetByCameraIDAsync(int cameraID)
        {
            var dp = new DynamicParameters();

            dp.Add("@CameraID", cameraID);

            using var conn = _factory.CreateConnection();

            return await conn.QueryFirstOrDefaultAsync<CameraConfig>(
                "CameraConfig_GetByCameraID",
                dp,
                commandType: CommandType.StoredProcedure
            );
        }

        // INSERT / UPDATE
        public async Task<int> SaveConfigAsync(CameraConfig model)
        {
            var dp = new DynamicParameters();

            dp.Add("@CameraConfigID", model.CameraConfigID);
            dp.Add("@CameraID", model.CameraID);


            dp.Add("@EnableFaceRecognition", model.EnableFaceRecognition);
            dp.Add("@EnableLineCrossing", model.EnableLineCrossing);
            dp.Add("@EnableRestrictedZone", model.EnableRestrictedZone);


            // JSON configurations
            dp.Add("@LineConfig", model.LineConfig);
            dp.Add("@RestrictedZoneConfig", model.RestrictedZoneConfig);

            // Uploaded images
            dp.Add("@Image", model.Image, DbType.Binary);


            dp.Add("@CreatedBy", 1);


            using var conn = _factory.CreateConnection();

            return await conn.ExecuteAsync("CameraConfig_Save",
                dp,
                commandType: CommandType.StoredProcedure
            );
        }

        public async Task<Dashboard> GetDashboardAsync(DateTime? countStartTime)
        {
            using var conn = _factory.CreateConnection();

            var dp = new DynamicParameters();
            dp.Add("@CompanyID", 1);
            dp.Add("@SiteID", 1);
            dp.Add("@From", countStartTime);

            using var result = await conn.QueryMultipleAsync("Camera_Dashboard", dp, commandType: CommandType.StoredProcedure);


            var dashboard = await result.ReadFirstOrDefaultAsync<Dashboard>() ?? new Dashboard();

            dashboard.Cameras = (await result.ReadAsync<Camera>()).ToList();

            return dashboard;

        }

        public async Task<List<CameraEvent>> GetCameraEventsAsync(CameraEvent filters)
        {
            using var conn = _factory.CreateConnection();

            var dp = new DynamicParameters();

            dp.Add("@CompanyID", 1);
            dp.Add("@SiteID", 1);

            dp.Add("@Status", filters.StatusFilter);
            dp.Add("@EventPriority", filters.EventPriorityFilter);
            dp.Add("@EventType", filters.EventTypeFilter);

            // NULL dates will default to today in SQL procedure
            dp.Add("@FromDate", filters.FromDate);
            dp.Add("@ToDate", filters.ToDate);

            var result = await conn.QueryAsync<CameraEvent>(
                "dbo.Camera_GetEvents",
                dp,
                commandType: CommandType.StoredProcedure
            );

            return result.ToList();
        }

        public async Task<List<Person>> GetEventPersonsAsync(int EventID)
        {
            using var conn = _factory.CreateConnection();

            var dp = new DynamicParameters();
            dp.Add("@CameraEventID", EventID);

            var result = await conn.QueryAsync<Person>(
                "Camera_GetEventPersons",
                dp,
                commandType: CommandType.StoredProcedure
            );


            

            return result.ToList();

        }

        public async Task<bool> CloseCameraEvents(CameraEvent model)
        {
            using var conn = _factory.CreateConnection();
            var dp = new DynamicParameters();

            dp.Add("@CameraEventID", model.CameraEventID);
            dp.Add("@ClosedBy", 1);
            dp.Add("@ClosedRemark", model.ClosedRemark);


            var result =  await conn.ExecuteAsync("Camera_CloseEvent", dp,commandType: CommandType.StoredProcedure);

            return result > 1;
        }
    }
}
