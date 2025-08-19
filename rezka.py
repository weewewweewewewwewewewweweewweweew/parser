# Этот код нужно вставить в редактор Cloudflare Worker

import requests
import re
from js import Response # Специальный объект для Cloudflare Workers

# Заголовки, чтобы выглядеть как браузер
HEADERS = {
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36'
}

# --- Функции из вашего скрипта (немного изменены) ---

def search_movie_and_get_url(query):
    search_url = 'https://hdrezka.ag/search/'
    params = {'do': 'search', 'subaction': 'search', 'q': query}
    try:
        response = requests.get(search_url, params=params, headers=HEADERS, timeout=10)
        response.raise_for_status()
        match = re.search(r'<div class="b-content__inline_item-link">\s*<a href="([^"]+)">', response.text)
        return match.group(1) if match else None
    except Exception:
        return None

def get_movie_details(html_content):
    details = {'english_title': 'N/A', 'year': 'N/A'}
    title_match = re.search(r'<div class="b-post__origtitle">([^<]+)</div>', html_content)
    if title_match: details['english_title'] = title_match.group(1).strip()
    year_match = re.search(r'Год:.*?<a[^>]+>(\d{4})</a>', html_content, re.DOTALL)
    if year_match: details['year'] = year_match.group(1).strip()
    return details

def get_franchise_movies(url):
    try:
        initial_response = requests.get(url, headers=HEADERS, timeout=10)
        initial_response.raise_for_status()
        initial_html_content = initial_response.text
    except Exception:
        return []

    current_page_details = get_movie_details(initial_html_content)
    franchise_block_match = re.search(r'<div class="b-post__partcontent">.*?<\/div>', initial_html_content, re.DOTALL)
    if not franchise_block_match: return []
    
    movie_rows = re.findall(r'<tr>(.*?)<\/tr>', franchise_block_match.group(0), re.DOTALL)
    if not movie_rows: return []

    detailed_movies_list = []
    for row_html in movie_rows:
        cells = re.findall(r'<td>(.*?)<\/td>', row_html, re.DOTALL)
        if len(cells) < 2: continue
        
        second_cell_html = cells[1]
        link_match = re.search(r'<a href="([^"]+)">(.*?)</a>', second_cell_html)
        
        if link_match:
            movie_url = link_match.group(1)
            try:
                movie_response = requests.get(movie_url, headers=HEADERS, timeout=10)
                movie_response.raise_for_status()
                details = get_movie_details(movie_response.text)
                detailed_movies_list.append(details)
            except Exception:
                continue
        else:
            detailed_movies_list.append(current_page_details)

    detailed_movies_list.reverse()
    return detailed_movies_list

# --- Основная точка входа для Cloudflare Worker ---

async def on_fetch(request, env):
    # Разрешаем запросы с любого источника (CORS)
    headers = {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type',
    }
    
    if request.method == 'OPTIONS':
        return Response(None, headers=headers)

    try:
        # Получаем название фильма из URL запроса
        url_params = request.url.split('?')[1]
        query = dict(param.split('=') for param in url_params.split('&')).get('query')
        
        if not query:
            return Response("Error: 'query' parameter is missing.", status=400, headers=headers)
        
        movie_title = requests.utils.unquote(query)
        
        # Запускаем логику парсера
        movie_url = search_movie_and_get_url(movie_title)
        if movie_url:
            franchise_movies = get_franchise_movies(movie_url)
            if franchise_movies:
                # Формируем ответ в нужном формате: "Название Год" на каждой новой строке
                result_text = "\n".join([f"{movie['english_title']} {movie['year']}" for movie in franchise_movies])
                return Response(result_text, headers=headers)
        
        return Response("Franchise not found.", status=404, headers=headers)

    except Exception as e:
        return Response(f"An error occurred: {str(e)}", status=500, headers=headers)
