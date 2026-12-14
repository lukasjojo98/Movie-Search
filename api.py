import os
from functools import lru_cache
import requests
from dotenv import load_dotenv

BASE_URL = "https://api.themoviedb.org/3/find/tt"
BASE_IMAGE_URL = "https://image.tmdb.org/t/p/"
IMAGE_SIZE = "w342"

BASE_URL_MOVIES = "https://api.themoviedb.org/3/"
MOVIE_IMAGE_SIZE = "w342"
MOVIE_BACKDROP_SIZE = "w1280"

FALLBACK_POSTER = "/static/poster-fallback.svg"
REQUEST_TIMEOUT = 5

load_dotenv(".env")
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")


def add_leading_zeros(number, total_length):
    return str(number).rjust(total_length, "0")


@lru_cache(maxsize=512)
def _fetch_find_by_imdb(imdb_id_str):
    if not TMDB_API_KEY:
        return None
    url = f"{BASE_URL}{imdb_id_str}?api_key={TMDB_API_KEY}&external_source=imdb_id"
    response = requests.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


@lru_cache(maxsize=512)
def _fetch_tmdb_json(endpoint, params_items):
    if not TMDB_API_KEY:
        return None
    params = dict(params_items)
    params["api_key"] = TMDB_API_KEY
    response = requests.get(f"{BASE_URL_MOVIES}{endpoint}", params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def find_poster_by_imdb_id(imdb_id):
    imdb_id_with_zeroes = add_leading_zeros(imdb_id, 7)
    try:
        data = _fetch_find_by_imdb(imdb_id_with_zeroes)
        results = (data or {}).get("movie_results") or []
        if results and results[0].get("poster_path"):
            return f"{BASE_IMAGE_URL}{IMAGE_SIZE}{results[0]['poster_path']}"
    except (requests.RequestException, ValueError, KeyError, IndexError):
        pass
    return FALLBACK_POSTER


def find_poster_by_imdb_id_backdrop(imdb_id):
    imdb_id_with_zeroes = add_leading_zeros(imdb_id, 7)
    try:
        data = _fetch_find_by_imdb(imdb_id_with_zeroes)
        results = (data or {}).get("movie_results") or []
        if results and results[0].get("backdrop_path"):
            return f"{BASE_IMAGE_URL}{MOVIE_BACKDROP_SIZE}{results[0]['backdrop_path']}"
    except (requests.RequestException, ValueError, KeyError, IndexError):
        pass
    return None


def find_actors(movie_id):
    if not TMDB_API_KEY or not movie_id:
        return []
    try:
        data = _fetch_tmdb_json(f"movie/{movie_id}/credits", (("language", "en-US"),))
        return ((data or {}).get("cast") or [])[:18]
    except (requests.RequestException, ValueError, KeyError):
        return []


def run_search(keyword):
    if not TMDB_API_KEY or not keyword:
        return FALLBACK_POSTER, [], ""
    try:
        data = _fetch_tmdb_json("search/movie", (("query", keyword),))
        results = (data or {}).get("results") or []
        if not results:
            return FALLBACK_POSTER, [], ""
        top = results[0]
        poster_path = top.get("poster_path")
        tmdb_id = top.get("id")
        actor_list = find_actors(tmdb_id) if tmdb_id else []
        image_url = f"{BASE_IMAGE_URL}{MOVIE_IMAGE_SIZE}{poster_path}" if poster_path else FALLBACK_POSTER
        overview_text = top.get("overview") or ""
        return image_url, actor_list, overview_text
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return FALLBACK_POSTER, [], ""


def get_actor_image(actor_name):
    if not TMDB_API_KEY or not actor_name:
        return None, ""
    try:
        data = _fetch_tmdb_json(
            "search/person",
            (
                ("language", "en-US"),
                ("query", actor_name),
                ("page", 1),
                ("include_adult", "false"),
            ),
        )
        results = (data or {}).get("results") or []
        if not results:
            return None, ""

        actor_id = results[0]["id"]
        profile_data = _fetch_tmdb_json(f"person/{actor_id}/images", ())
        profiles = (profile_data or {}).get("profiles") or []
        profile_path = profiles[0].get("file_path") if profiles else None

        bio_data = _fetch_tmdb_json(f"person/{actor_id}", (("language", "en-US"),))
        bio_text = (bio_data or {}).get("biography") or ""

        image_url = f"https://image.tmdb.org/t/p/w342{profile_path}" if profile_path else None
        return image_url, bio_text
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return None, ""
