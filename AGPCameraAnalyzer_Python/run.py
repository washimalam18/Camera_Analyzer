import logging
import uvicorn
from config.config import (LOG_FILE,)



if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.FileHandler(LOG_FILE),logging.StreamHandler()])
    
    uvicorn.run("app.main:app", host = "0.0.0.0", port = 5500, reload = False, log_level = "info")








    
 