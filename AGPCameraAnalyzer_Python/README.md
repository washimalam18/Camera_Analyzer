AGPCameraAnalyzer_Python.

Requirements

Windows 10/11

Python 3.13

1. Install Python

Download: https://www.python.org/downloads/

Verify installation:

python --version

2. Install Dependencies

Open Command Prompt in the folder AGPCameraAnalyzer_Python.

Run:

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

3. Run

In the same CMD window, execute:

python run.py

The API will start on port 5500.



4. Stop

Press: CTRL + C


-- For developer
1.
    Open Command Prompt in the folder AGPCameraAnalyzer_Python.
    Run: pip freeze > requirements.txt --  for create or update requirements file

2.
    Table:
        Create table Cameras
        Create table CameraConfigs
        Create table CameraEvents
3.  
    SP:
        CREATE Camera_Dashboard
        CREATE Camera_All

        CREATE Camera_GetAll
        CREATE Camera_GetByID
        CREATE Camera_Save 

        CREATE CameraConfig_GetByCameraID
        CREATE CameraConfig_Save
        
        CREATE Camera_SaveEvent
        CREATE Camera_CloseEvent
        CREATE Camera_GetEvents
        CREATE Camera_SaveEventFaceID
        CREATE Camera_GetEventPersons
