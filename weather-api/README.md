# Weather by city

Compare daily temperatures in Bishkek, Deggendorf and Potsdam.

The default example uses 15 synthetic days per city. The means are 16, 12 and 10 °C. Missing days stay visible in the results. The three tests include a failed HTTP request and a partial time series.

## Run

Use Python 3.13 in a fresh environment. Run these commands from this folder.

~~~
python -m pip install -r requirements.txt
python run.py
python -m unittest -v
~~~

To retrieve observations, use “python run.py --live”. Data provider for live requests is [Open-Meteo](https://open-meteo.com/). The program checks the dates and units before writing the summary and chart.
