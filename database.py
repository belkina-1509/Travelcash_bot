"""
Модуль для работы с базой данных SQLite
"""
import sqlite3
import os
from typing import List, Optional, Dict, Tuple
from datetime import datetime


class Database:
    """Класс для работы с базой данных путешествий"""
    
    def __init__(self, db_path: str = "travelcash.db"):
        """
        Инициализация базы данных
        
        Args:
            db_path: Путь к файлу базы данных
        """
        self.db_path = db_path
        self.init_database()
    
    def get_connection(self) -> sqlite3.Connection:
        """Создает и возвращает соединение с базой данных"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def init_database(self):
        """Инициализирует структуру базы данных"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Таблица путешествий
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                from_country TEXT NOT NULL,
                to_country TEXT NOT NULL,
                from_currency TEXT NOT NULL,
                to_currency TEXT NOT NULL,
                exchange_rate REAL NOT NULL,
                balance_from REAL NOT NULL DEFAULT 0,
                balance_to REAL NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, from_country, to_country)
            )
        """)
        
        # Таблица расходов
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount_to REAL NOT NULL,
                amount_from REAL NOT NULL,
                description TEXT,
                category TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (trip_id) REFERENCES trips(id) ON DELETE CASCADE
            )
        """)
        
        # Добавляем колонку category, если её нет (для существующих баз данных)
        try:
            cursor.execute("ALTER TABLE expenses ADD COLUMN category TEXT")
        except sqlite3.OperationalError:
            pass  # Колонка уже существует
        
        conn.commit()
        conn.close()
    
    def create_trip(self, user_id: int, from_country: str, to_country: str,
                   from_currency: str, to_currency: str, exchange_rate: float,
                   initial_balance_from: float, initial_balance_to: float) -> Optional[int]:
        """
        Создает новое путешествие
        
        Args:
            user_id: ID пользователя Telegram
            from_country: Страна отправления
            to_country: Страна назначения
            from_currency: Валюта отправления
            to_currency: Валюта назначения
            exchange_rate: Курс обмена
            initial_balance_from: Начальный баланс в валюте отправления
            initial_balance_to: Начальный баланс в валюте назначения
        
        Returns:
            ID созданного путешествия или None в случае ошибки
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Делаем все другие путешествия пользователя неактивными
            cursor.execute("""
                UPDATE trips SET is_active = 0 WHERE user_id = ?
            """, (user_id,))
            
            # Создаем новое путешествие
            cursor.execute("""
                INSERT INTO trips (user_id, from_country, to_country, from_currency, 
                                 to_currency, exchange_rate, balance_from, balance_to, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (user_id, from_country, to_country, from_currency, to_currency,
                  exchange_rate, initial_balance_from, initial_balance_to))
            
            trip_id = cursor.lastrowid
            conn.commit()
            return trip_id
            
        except sqlite3.IntegrityError:
            conn.rollback()
            return None
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при создании путешествия: {e}")
            return None
        finally:
            conn.close()
    
    def get_active_trip(self, user_id: int) -> Optional[Dict]:
        """
        Получает активное путешествие пользователя
        
        Args:
            user_id: ID пользователя Telegram
        
        Returns:
            Словарь с данными путешествия или None
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM trips WHERE user_id = ? AND is_active = 1
        """, (user_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def get_all_trips(self, user_id: int) -> List[Dict]:
        """
        Получает все путешествия пользователя
        
        Args:
            user_id: ID пользователя Telegram
        
        Returns:
            Список словарей с данными путешествий
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM trips WHERE user_id = ? ORDER BY created_at DESC
        """, (user_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def switch_trip(self, user_id: int, trip_id: int) -> bool:
        """
        Переключает активное путешествие
        
        Args:
            user_id: ID пользователя Telegram
            trip_id: ID путешествия
        
        Returns:
            True если успешно, False в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Проверяем, что путешествие принадлежит пользователю
            cursor.execute("""
                SELECT id FROM trips WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            if not cursor.fetchone():
                return False
            
            # Делаем все путешествия неактивными
            cursor.execute("""
                UPDATE trips SET is_active = 0 WHERE user_id = ?
            """, (user_id,))
            
            # Активируем выбранное
            cursor.execute("""
                UPDATE trips SET is_active = 1 WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            conn.commit()
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при переключении путешествия: {e}")
            return False
        finally:
            conn.close()
    
    def update_exchange_rate(self, trip_id: int, user_id: int, new_rate: float) -> bool:
        """
        Обновляет курс обмена для путешествия
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
            new_rate: Новый курс обмена
        
        Returns:
            True если успешно, False в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Получаем текущий баланс
            cursor.execute("""
                SELECT balance_to FROM trips WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            row = cursor.fetchone()
            if not row:
                return False
            
            balance_to = row[0]
            
            # Пересчитываем баланс в валюте отправления
            new_balance_from = balance_to * new_rate
            
            # Обновляем курс и баланс
            cursor.execute("""
                UPDATE trips 
                SET exchange_rate = ?, balance_from = ?
                WHERE id = ? AND user_id = ?
            """, (new_rate, new_balance_from, trip_id, user_id))
            
            conn.commit()
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при обновлении курса: {e}")
            return False
        finally:
            conn.close()
    
    def add_expense(self, trip_id: int, user_id: int, amount_to: float,
                   amount_from: float, category: Optional[str] = None, 
                   description: Optional[str] = None) -> Optional[int]:
        """
        Добавляет расход к путешествию
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
            amount_to: Сумма расхода в валюте назначения
            amount_from: Сумма расхода в валюте отправления
            category: Категория расхода (опционально)
            description: Описание расхода (опционально)
        
        Returns:
            ID созданного расхода если успешно, None в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Проверяем баланс
            cursor.execute("""
                SELECT balance_to, balance_from FROM trips 
                WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            row = cursor.fetchone()
            if not row:
                return None
            
            balance_to = row[0]
            balance_from = row[1]
            
            # Проверяем, достаточно ли средств
            if balance_to < amount_to:
                return None
            
            # Вычитаем из баланса
            new_balance_to = balance_to - amount_to
            new_balance_from = balance_from - amount_from
            
            # Обновляем баланс
            cursor.execute("""
                UPDATE trips 
                SET balance_to = ?, balance_from = ?
                WHERE id = ? AND user_id = ?
            """, (new_balance_to, new_balance_from, trip_id, user_id))
            
            # Добавляем запись о расходе
            cursor.execute("""
                INSERT INTO expenses (trip_id, user_id, amount_to, amount_from, category, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (trip_id, user_id, amount_to, amount_from, category, description))
            
            expense_id = cursor.lastrowid
            conn.commit()
            return expense_id
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при добавлении расхода: {e}")
            return None
        finally:
            conn.close()
    
    def get_expense(self, expense_id: int, user_id: int) -> Optional[Dict]:
        """
        Получает расход по ID
        
        Args:
            expense_id: ID расхода
            user_id: ID пользователя Telegram
        
        Returns:
            Словарь с данными расхода или None
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM expenses 
            WHERE id = ? AND user_id = ?
        """, (expense_id, user_id))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    def update_expense(self, expense_id: int, user_id: int, new_amount_to: float,
                      new_amount_from: float, new_category: Optional[str] = None) -> bool:
        """
        Обновляет расход
        
        Args:
            expense_id: ID расхода
            user_id: ID пользователя Telegram
            new_amount_to: Новая сумма в валюте назначения
            new_amount_from: Новая сумма в валюте отправления
            new_category: Новая категория (опционально)
        
        Returns:
            True если успешно, False в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Получаем старый расход
            cursor.execute("""
                SELECT trip_id, amount_to, amount_from FROM expenses 
                WHERE id = ? AND user_id = ?
            """, (expense_id, user_id))
            
            row = cursor.fetchone()
            if not row:
                return False
            
            trip_id = row[0]
            old_amount_to = row[1]
            old_amount_from = row[2]
            
            # Получаем текущий баланс
            cursor.execute("""
                SELECT balance_to, balance_from FROM trips 
                WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            balance_row = cursor.fetchone()
            if not balance_row:
                return False
            
            balance_to = balance_row[0]
            balance_from = balance_row[1]
            
            # Возвращаем старую сумму в баланс
            balance_to += old_amount_to
            balance_from += old_amount_from
            
            # Проверяем, достаточно ли средств для новой суммы
            if balance_to < new_amount_to:
                return False
            
            # Вычитаем новую сумму из баланса
            new_balance_to = balance_to - new_amount_to
            new_balance_from = balance_from - new_amount_from
            
            # Обновляем баланс
            cursor.execute("""
                UPDATE trips 
                SET balance_to = ?, balance_from = ?
                WHERE id = ? AND user_id = ?
            """, (new_balance_to, new_balance_from, trip_id, user_id))
            
            # Обновляем расход
            cursor.execute("""
                UPDATE expenses 
                SET amount_to = ?, amount_from = ?, category = ?
                WHERE id = ? AND user_id = ?
            """, (new_amount_to, new_amount_from, new_category, expense_id, user_id))
            
            conn.commit()
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при обновлении расхода: {e}")
            return False
        finally:
            conn.close()
    
    def get_expenses(self, trip_id: int, user_id: int, limit: int = 50, 
                    category: Optional[str] = None) -> List[Dict]:
        """
        Получает историю расходов для путешествия
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
            limit: Максимальное количество записей
            category: Фильтр по категории (опционально)
        
        Returns:
            Список словарей с данными расходов
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if category:
            cursor.execute("""
                SELECT * FROM expenses 
                WHERE trip_id = ? AND user_id = ? AND category = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (trip_id, user_id, category, limit))
        else:
            cursor.execute("""
                SELECT * FROM expenses 
                WHERE trip_id = ? AND user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (trip_id, user_id, limit))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def get_categories(self, user_id: int) -> List[str]:
        """
        Получает список всех категорий для пользователя (общие для всех путешествий)

        Args:
            user_id: ID пользователя Telegram

        Returns:
            Список уникальных категорий
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT category FROM expenses
            WHERE user_id = ? AND category IS NOT NULL AND category != ''
            ORDER BY category
        """, (user_id,))

        rows = cursor.fetchall()
        conn.close()

        return [row[0] for row in rows if row[0]]
    
    def get_expenses_summary_by_category(self, trip_id: int, user_id: int) -> List[Dict]:
        """
        Получает сводку расходов по категориям для конкретного путешествия
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
        
        Returns:
            Список словарей с категорией и суммами расходов
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                category,
                COALESCE(SUM(amount_to), 0) as total_to,
                COALESCE(SUM(amount_from), 0) as total_from,
                COUNT(*) as count
            FROM expenses
            WHERE trip_id = ? AND user_id = ? AND category IS NOT NULL AND category != ''
            GROUP BY category
            ORDER BY total_to DESC
        """, (trip_id, user_id))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def rename_category(self, user_id: int, old_category: str, new_category: str) -> bool:
        """
        Переименовывает категорию во всех расходах пользователя
        
        Args:
            user_id: ID пользователя Telegram
            old_category: Старое название категории
            new_category: Новое название категории
        
        Returns:
            True если успешно, False в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Проверяем, что новая категория не пустая
            if not new_category or not new_category.strip():
                return False
            
            new_category = new_category.strip()
            
            # Проверяем, что новая категория не совпадает с существующей
            if new_category == old_category:
                return False
            
            # Обновляем все расходы с этой категорией
            cursor.execute("""
                UPDATE expenses
                SET category = ?
                WHERE user_id = ? AND category = ?
            """, (new_category, user_id, old_category))
            
            conn.commit()
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при переименовании категории: {e}")
            return False
        finally:
            conn.close()
    
    def get_balance(self, trip_id: int, user_id: int) -> Optional[Tuple[float, float]]:
        """
        Получает баланс путешествия
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
        
        Returns:
            Кортеж (balance_to, balance_from) или None
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT balance_to, balance_from FROM trips 
            WHERE id = ? AND user_id = ?
        """, (trip_id, user_id))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return (row[0], row[1])
        return None
    
    def delete_trip(self, trip_id: int, user_id: int) -> bool:
        """
        Удаляет путешествие и все связанные расходы
        
        Args:
            trip_id: ID путешествия
            user_id: ID пользователя Telegram
        
        Returns:
            True если успешно, False в противном случае
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Проверяем, что путешествие принадлежит пользователю
            cursor.execute("""
                SELECT id FROM trips WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            if not cursor.fetchone():
                return False
            
            # Удаляем путешествие (расходы удалятся автоматически благодаря ON DELETE CASCADE)
            cursor.execute("""
                DELETE FROM trips WHERE id = ? AND user_id = ?
            """, (trip_id, user_id))
            
            conn.commit()
            return True
            
        except Exception as e:
            conn.rollback()
            print(f"Ошибка при удалении путешествия: {e}")
            return False
        finally:
            conn.close()

