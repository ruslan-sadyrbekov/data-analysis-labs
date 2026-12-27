# Offline HTML parsing

Extract games, movies and apartment listings from four local HTML files.

I used Beautiful Soup to parse three games, two movies and ten fictional apartments. The tests also check empty selections, links and SQLite output. No live websites are required.

## Run

Use Python 3.13 in a fresh environment. Run these commands from this folder.

~~~
python -m pip install -r requirements.txt
python run.py
python -m unittest -v
~~~
