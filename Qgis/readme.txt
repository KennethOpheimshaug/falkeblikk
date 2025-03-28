This is a collection of scripts that implement QGIS and handles ,as of for now, weather fro MET API.
Main objective is that it collects from the API and saves it in directories - and then updates QGIS.
You need QGIS, OSGeo4W and GDal installed whith the paths and enviroment set up correctly. It's a painfull
task to to that - and I'm not quite sure how it worsk in details, but google is your friend. 
It needs to be run by the OSGeo4W python interpreter, see how to run from terminal down below.

About QGIS:
    QGIS is a geographic information system (GIS) software that is free and open-source. 
    QGIS supports Windows, macOS, and Linux. It supports viewing, editing, printing, and analysis 
    of geospatial data in a range of data formats. Its name comes from an abbreviation of its previous name, Quantum GIS.

Although it seems pretty straight forward to implement .png to QGIS, its not. The scripts 
also reproject, add customized ground control points (GCP) and add coordinate reference systems (CRS), EPSG:25832, before 
converting the .png to .tif for correctly displaying in the map. 

Todo: 
    Automaticly download radar images to Radar directory
    Run overlay.py on current and been files
    Implement those in MET API-group 
        -> current
        -> been {file_day 1, file_day 2, file_day 3}


Tree directory:
    Frost API
        -> logs
            -> radar
                -> current
                    *file - overlay of latest image
                -> been
                    *file - overlay of accumulated images
Main objective: 
    Automaticly download and convert .png from MET API.
    Implement correctly in group and layer-name in QGIS.
    Continously update the data.


Scripts in play (so far) are: 
    convertion.py
    handle_overlay.py



How to run from terminal:
    C:\OSGeo4W\apps\Python312\python.exe c:/Users/KennethOpheimshaug/Dev/geosint/Qgis/convertion.py
    C:\OSGeo4W\apps\Python312\python.exe c:/Users/KennethOpheimshaug/Dev/geosint/Qgis/handle_overlay.py