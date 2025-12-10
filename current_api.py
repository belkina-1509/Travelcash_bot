"""
Модуль для работы с API api.exchangerate.host
"""
import os
import time
import requests
from typing import Optional, Dict, Tuple
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

API_KEY = os.getenv("ACCESS_KEY")
API_URL = "http://api.exchangerate.host/convert"

# Кэш для курсов валют (ключ: (from_currency, to_currency), значение: (rate, timestamp))
# Курсы кэшируются на 5 минут (300 секунд)
_exchange_rate_cache: Dict[Tuple[str, str], Tuple[float, float]] = {}
CACHE_DURATION = 300  # 5 минут в секундах

# Последнее время запроса (для ограничения частоты запросов)
_last_request_time = 0
MIN_REQUEST_INTERVAL = 1.0  # Минимальный интервал между запросами (1 секунда)


def convert_currency(amount: float, from_currency: str, to_currency: str) -> Optional[float]:
    """
    Конвертирует валюту через API api.exchangerate.host
    
    Args:
        amount: Сумма для конвертации
        from_currency: Код валюты источника (например, 'USD')
        to_currency: Код валюты назначения (например, 'EUR')
    
    Returns:
        Конвертированная сумма или None в случае ошибки
    """
    if not API_KEY:
        return None
    
    global _last_request_time
    
    # Ограничение частоты запросов
    current_time = time.time()
    time_since_last_request = current_time - _last_request_time
    if time_since_last_request < MIN_REQUEST_INTERVAL:
        time.sleep(MIN_REQUEST_INTERVAL - time_since_last_request)
    
    try:
        params = {
            "access_key": API_KEY,
            "from": from_currency.upper(),
            "to": to_currency.upper(),
            "amount": amount
        }
        
        response = requests.get(API_URL, params=params, timeout=10)
        
        # Обработка ошибки 429 (Too Many Requests)
        if response.status_code == 429:
            print(f"⚠️ Превышен лимит запросов к API (429). Подождите немного перед следующим запросом.")
            return None
        
        response.raise_for_status()
        
        data = response.json()
        
        # Проверяем успешность запроса
        if data.get("success") and "result" in data:
            _last_request_time = time.time()
            return float(data["result"])
        else:
            error_info = data.get("error", {})
            error_code = error_info.get("code", "unknown")
            error_message = error_info.get("info", "Неизвестная ошибка")
            print(f"Ошибка API: {error_code} - {error_message}")
            return None
            
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 429:
            print(f"⚠️ Превышен лимит запросов к API (429). Подождите немного перед следующим запросом.")
        else:
            print(f"HTTP ошибка при запросе к API: {e}")
        return None
    except requests.exceptions.RequestException as e:
        print(f"Ошибка при запросе к API: {e}")
        return None
    except (ValueError, KeyError) as e:
        print(f"Ошибка при обработке ответа API: {e}")
        return None


def get_exchange_rate(from_currency: str, to_currency: str) -> Optional[float]:
    """
    Получает текущий курс обмена между двумя валютами
    Возвращает курс в формате: 1 to_currency = X from_currency
    Использует кэширование для уменьшения количества запросов к API
    
    Args:
        from_currency: Код валюты источника
        to_currency: Код валюты назначения
    
    Returns:
        Курс обмена (сколько from_currency за 1 to_currency) или None в случае ошибки
    """
    # Нормализуем коды валют
    from_curr = from_currency.upper()
    to_curr = to_currency.upper()
    
    # Проверяем кэш
    cache_key = (to_curr, from_curr)
    current_time = time.time()
    
    if cache_key in _exchange_rate_cache:
        cached_rate, cached_time = _exchange_rate_cache[cache_key]
        # Если кэш еще актуален (менее 5 минут)
        if current_time - cached_time < CACHE_DURATION:
            return cached_rate
    
    # Конвертируем 1 to_currency в from_currency для получения курса
    # Это даст нам количество from_currency за 1 to_currency
    result = convert_currency(1.0, to_curr, from_curr)
    
    # Сохраняем в кэш, если запрос успешен
    if result is not None:
        _exchange_rate_cache[cache_key] = (result, current_time)
    
    return result


def get_currency_for_country(country_name: str) -> Optional[str]:
    """
    Получает код валюты для страны
    
    Args:
        country_name: Название страны
    
    Returns:
        Код валюты (например, 'USD') или None
    """
    # Маппинг стран на валюты (основные страны)
    country_to_currency = {
        "россия": "RUB",
        "russia": "RUB",
        "сша": "USD",
        "usa": "USD",
        "united states": "USD",
        "китай": "CNY",
        "china": "CNY",
        "европа": "EUR",
        "europe": "EUR",
        "германия": "EUR",
        "germany": "EUR",
        "франция": "EUR",
        "france": "EUR",
        "италия": "EUR",
        "italy": "EUR",
        "испания": "EUR",
        "spain": "EUR",
        "великобритания": "GBP",
        "united kingdom": "GBP",
        "uk": "GBP",
        "япония": "JPY",
        "japan": "JPY",
        "канада": "CAD",
        "canada": "CAD",
        "австралия": "AUD",
        "australia": "AUD",
        "швейцария": "CHF",
        "switzerland": "CHF",
        "турция": "TRY",
        "turkey": "TRY",
        "тайланд": "THB",
        "thailand": "THB",
        "индия": "INR",
        "india": "INR",
        "бразилия": "BRL",
        "brazil": "BRL",
        "мексика": "MXN",
        "mexico": "MXN",
        "южная корея": "KRW",
        "south korea": "KRW",
        "сингапур": "SGD",
        "singapore": "SGD",
        "оаэ": "AED",
        "uae": "AED",
        "united arab emirates": "AED",
        "польша": "PLN",
        "poland": "PLN",
        "чехия": "CZK",
        "czech republic": "CZK",
        "греция": "EUR",
        "greece": "EUR",
        "португалия": "EUR",
        "portugal": "EUR",
        "нидерланды": "EUR",
        "netherlands": "EUR",
        "бельгия": "EUR",
        "belgium": "EUR",
        "австрия": "EUR",
        "austria": "EUR",
        "швеция": "SEK",
        "sweden": "SEK",
        "норвегия": "NOK",
        "norway": "NOK",
        "дания": "DKK",
        "denmark": "DKK",
        "финляндия": "EUR",
        "finland": "EUR",
        "израиль": "ILS",
        "israel": "ILS",
        "египет": "EGP",
        "egypt": "EGP",
        "юар": "ZAR",
        "south africa": "ZAR",
        "аргентина": "ARS",
        "argentina": "ARS",
        "чили": "CLP",
        "chile": "CLP",
        "новая зеландия": "NZD",
        "new zealand": "NZD",
        "малайзия": "MYR",
        "malaysia": "MYR",
        "индонезия": "IDR",
        "indonesia": "IDR",
        "филиппины": "PHP",
        "philippines": "PHP",
        "вьетнам": "VND",
        "vietnam": "VND",
        "украина": "UAH",
        "ukraine": "UAH",
        "казахстан": "KZT",
        "kazakhstan": "KZT",
        "беларусь": "BYN",
        "belarus": "BYN",
        "марокко": "MAD",
        "morocco": "MAD",
    }
    
    country_lower = country_name.lower().strip()
    return country_to_currency.get(country_lower)


def clear_cache():
    """
    Очищает кэш курсов валют
    Полезно при необходимости получить свежие данные
    """
    global _exchange_rate_cache
    _exchange_rate_cache.clear()


def check_currencies_available(from_currency: str, to_currency: str) -> Tuple[bool, Optional[str]]:
    """
    Проверяет доступность валют через API
    
    Args:
        from_currency: Код валюты источника
        to_currency: Код валюты назначения
    
    Returns:
        Кортеж (успех, сообщение об ошибке)
    """
    try:
        rate = get_exchange_rate(from_currency, to_currency)
        if rate is not None:
            return True, None
        else:
            return False, (
                "Не удалось получить курс для указанных валют.\n"
                "Возможно, превышен лимит запросов к API. "
                "Подождите 1-2 минуты и попробуйте снова."
            )
    except Exception as e:
        return False, f"Ошибка при проверке валют: {str(e)}"

