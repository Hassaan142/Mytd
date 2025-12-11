# myTD2 Backend

###### Set up
* Install system dependencies - run the Dockerfile (see [`./DockerFile`](src/Dockerfile)).
* Setup PostgreSQL database and extensions (see [`../docker-compose.yml`](docker-compose.yml)).
* Setup caching server (see [`../docker-compose.yml`](docker-compose.yml)).
* Create virtual environment: `python3 -m venv ~/mytd2_venv`.
* Activate virtual environment `source ~/mytd2_venv/bin/activate`.
* Change directory to `./src`.
* Create `.env` file to configure database and other settings (see [`.src/mytd2/settings_base.py`](src/mytd2/settings_base.py); you should also turn on `DEBUG`).
* Install application dependencies: `pip install -r requirements.txt`.
* Initialize application: `LOAD_ADMIN_APP=1 python3 manage.py migrate && python manage.py createsuperuser`.

###### Run development server
    python3 manage.py runserver 0.0.0.0:8000

###### Run tests
    python3 manage.py test
    
###### Run admin application
    SERVICE_ID=admin python3 manage.py runserver 0.0.0.0:8080
For development purposes it is possible to load the admin application along the API application by setting the `LOAD_ADMIN_APP` environment variable (for example in your local `.env` file). When running the API application the admin interface can then be accessed on `/admin/`.
