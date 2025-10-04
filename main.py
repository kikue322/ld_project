import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import os
import glob
import random
import time

# Проверяем наличие watchdog
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler

    WATCHDOG_AVAILABLE = True
    print("Watchdog доступен")
except ImportError:
    WATCHDOG_AVAILABLE = False
    print("Watchdog не установлен, используем периодическую проверку")


class PhotoWatcher(FileSystemEventHandler):
    def __init__(self, app, folder_path):
        self.app = app
        self.folder_path = folder_path

    def on_created(self, event):
        """Вызывается при создании нового файла в папке"""
        if not event.is_directory and self.is_image_file(event.src_path):
            print(f"Обнаружено новое изображение: {event.src_path}")
            # Добавляем новое фото в список
            self.app.add_new_photo(event.src_path)

    def is_image_file(self, file_path):
        """Проверяет, является ли файл изображением"""
        image_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif')
        return file_path.lower().endswith(image_extensions)


class PhotoViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("Фото-просмотрщик")

        # Сразу открываем в полноэкранном режиме
        self.is_fullscreen = True
        self.root.attributes("-fullscreen", True)

        # ПУТЬ К ПАПКЕ С ФОТОГРАФИЯМИ - УКАЖИТЕ ВАШ ПУТЬ ЗДЕСЬ!
        self.photos_folder = "Pictures"  # ← ЗАМЕНИТЕ НА ВАШ ПУТЬ!

        # Преобразуем путь в абсолютный для надежности
        self.photos_folder = self.get_absolute_path(self.photos_folder)

        # Создаем папку, если она не существует
        if not os.path.exists(self.photos_folder):
            os.makedirs(self.photos_folder)
            print(f"Создана папка: {self.photos_folder}")

        print(f"Используется папка: {self.photos_folder}")

        # Переменные для хранения путей к фото
        self.photos = []
        self.current_photo_path = None
        self.known_files = set()  # Для отслеживания известных файлов
        self.analyzed_photos = {}  # Для отслеживания проанализированных фото и их результатов
        self.pending_photos = []  # Очередь фото для обработки
        self.auto_show_active = False  # Флаг автоматического показа
        self.is_waiting_mode = False  # Флаг режима ожидания
        self.after_id = None  # ID для отмены запланированных задач

        # Создаем интерфейс
        self.create_widgets()

        # Автоматически загружаем фото при запуске
        self.load_photos_on_start()

        # Запускаем отслеживание изменений в папке
        self.start_file_monitoring()

        # Добавляем обработчик клавиши Escape для выхода из полноэкранного режима
        self.root.bind("<Escape>", self.toggle_fullscreen)

    def get_absolute_path(self, path):
        """Преобразует путь в абсолютный"""
        if os.path.isabs(path):
            return path
        else:
            return os.path.abspath(path)

    def start_file_monitoring(self):
        """Запускает отслеживание изменений в папке"""
        if WATCHDOG_AVAILABLE:
            # Используем watchdog для реального времени
            self.event_handler = PhotoWatcher(self, self.photos_folder)
            self.observer = Observer()
            self.observer.schedule(self.event_handler, self.photos_folder, recursive=False)
            self.observer.start()
            print(f"Начато отслеживание папки с помощью watchdog: {self.photos_folder}")
        else:
            # Используем периодическую проверку
            print(f"Начата периодическая проверка папки: {self.photos_folder}")
            self.check_for_new_files()

    def check_for_new_files(self):
        """Периодически проверяет папку на наличие новых файлов"""
        current_files = set()

        # Получаем все файлы в папке
        if os.path.exists(self.photos_folder):
            for file in os.listdir(self.photos_folder):
                file_path = os.path.join(self.photos_folder, file)
                if os.path.isfile(file_path) and self.is_image_file(file_path):
                    current_files.add(file_path)

        # Находим новые файлы
        new_files = current_files - self.known_files
        for file_path in new_files:
            print(f"Обнаружено новое изображение: {file_path}")
            self.add_new_photo(file_path)

        # Обновляем список известных файлов
        self.known_files = current_files

        # Планируем следующую проверку через 2 секунды
        if hasattr(self, 'root') and self.root.winfo_exists():
            self.root.after(2000, self.check_for_new_files)

    def is_image_file(self, file_path):
        """Проверяет, является ли файл изображением"""
        image_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif')
        return file_path.lower().endswith(image_extensions)

    def stop_file_monitoring(self):
        """Останавливает отслеживание изменений в папке"""
        if WATCHDOG_AVAILABLE and hasattr(self, 'observer'):
            self.observer.stop()
            self.observer.join()

    def add_new_photo(self, photo_path):
        """Добавляет новое фото и ставит в очередь на показ"""
        # Добавляем фото в общий список, если его там нет
        if photo_path not in self.photos:
            self.photos.append(photo_path)
            self.photos.sort()  # Сортируем для сохранения порядка
            print(f"Добавлено новое фото: {os.path.basename(photo_path)}")

        # Добавляем фото в очередь на показ (только если еще не анализировалось)
        if photo_path not in self.pending_photos and photo_path not in self.analyzed_photos:
            self.pending_photos.append(photo_path)
            print(f"Фото добавлено в очередь: {os.path.basename(photo_path)}")

        # Если мы в режиме ожидания и появилось фото, переключаемся на режим просмотра
        if self.is_waiting_mode and self.photos:
            print("Переход из режима ожидания в режим просмотра")
            self.start_viewing()

        # Если мы в режиме просмотра, активируем автоматический показ
        if hasattr(self, 'image_label') and self.image_label.winfo_exists() and not self.is_waiting_mode:
            if not self.auto_show_active and self.pending_photos:
                print("Запуск автоматического показа из add_new_photo")
                self.start_auto_show()

    def create_widgets(self):
        """Создает элементы интерфейса"""
        # Очищаем окно перед созданием новых виджетов
        for widget in self.root.winfo_children():
            widget.destroy()

        # Сбрасываем флаг режима ожидания
        self.is_waiting_mode = False

        # Основной фрейм
        main_frame = tk.Frame(self.root, bg='lightgray')
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Кнопка "Начать" по центру
        self.start_button = tk.Button(
            main_frame,
            text="Начать просмотр фото",
            command=self.start_viewing,
            font=("Arial", 24),
            bg='blue',
            fg='white',
            width=25,
            height=4
        )
        self.start_button.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # Метка для отображения информации о папке
        self.folder_info = tk.Label(
            main_frame,
            text=f"Папка: {self.photos_folder}",
            font=("Arial", 14),
            bg='lightgray',
            wraplength=700,
            justify=tk.CENTER
        )
        self.folder_info.place(relx=0.5, rely=0.8, anchor=tk.CENTER)

    def load_photos_on_start(self):
        """Загружает фото при запуске приложения"""
        # Проверяем существование папки
        if not os.path.exists(self.photos_folder):
            error_text = f"Папка не найдена: {self.photos_folder}\n\n"
            error_text += "Текущая директория: " + os.getcwd()
            self.folder_info.config(text=error_text, fg='red', justify=tk.CENTER)
            return

        self.load_photos()

        # Инициализируем список известных файлов
        self.known_files = set(self.photos)

    def load_photos(self):
        """Загружает пути к фото из указанной папки"""
        supported_formats = ('*.jpg', '*.jpeg', '*.png', '*.gif', '*.bmp', '*.webp', '*.tiff', '*.tif')
        self.photos = []

        print(f"Ищем фото в папке: {self.photos_folder}")

        # Проверяем существование папки
        if not os.path.exists(self.photos_folder):
            print(f"Папка не существует: {self.photos_folder}")
            return

        # Получаем список всех файлов в папке для диагностики
        all_files = os.listdir(self.photos_folder)
        print(f"Все файлы в папке: {all_files}")

        for file in all_files:
            file_path = os.path.join(self.photos_folder, file)
            if os.path.isfile(file_path) and self.is_image_file(file_path):
                self.photos.append(file_path)
                print(f"Найдено изображение: {file}")

        # Дополнительно используем glob для поиска по шаблонам
        for format in supported_formats:
            pattern = os.path.join(self.photos_folder, format)
            found_files = glob.glob(pattern)
            for file_path in found_files:
                if file_path not in self.photos:
                    self.photos.append(file_path)
                    print(f"Найдено изображение через glob: {os.path.basename(file_path)}")

            # Ищем файлы с расширениями в верхнем регистре
            pattern_upper = os.path.join(self.photos_folder, format.upper())
            found_files_upper = glob.glob(pattern_upper)
            for file_path in found_files_upper:
                if file_path not in self.photos:
                    self.photos.append(file_path)
                    print(f"Найдено изображение через glob (верхний регистр): {os.path.basename(file_path)}")

        # Удаляем дубликаты и сортируем
        self.photos = list(set(self.photos))
        self.photos.sort()

        print(f"Всего найдено уникальных фото: {len(self.photos)}")
        if self.photos:
            print(f"Список найденных фото: {[os.path.basename(p) for p in self.photos]}")
        else:
            print("Фото не найдены!")

    def start_viewing(self):
        """Начинает просмотр фотографий"""
        print(f"Начало просмотра. Фото в папке: {len(self.photos)}")

        if not self.photos:
            # Если фото нет, переходим в режим ожидания
            print("Переход в режим ожидания")
            self.create_waiting_interface()
            return

        # Создаем интерфейс для просмотра фото
        self.create_photo_viewer()

        # Добавляем все существующие фото в очередь
        for photo in self.photos:
            if photo not in self.analyzed_photos and photo not in self.pending_photos:
                self.pending_photos.append(photo)

        print(f"Фото в очереди: {len(self.pending_photos)}")

        # Запускаем автоматический показ
        if self.pending_photos:
            print("Запуск автоматического показа")
            self.start_auto_show()

    def create_waiting_interface(self):
        """Создает интерфейс ожидания, когда фото нет"""
        # Очищаем окно перед созданием новых виджетов
        for widget in self.root.winfo_children():
            widget.destroy()

        # Устанавливаем флаг режима ожидания
        self.is_waiting_mode = True

        # Основной фрейм
        main_frame = tk.Frame(self.root, bg='lightgray')
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Текст ожидания
        waiting_label = tk.Label(
            main_frame,
            text="Ожидание объекта анализа",
            font=("Arial", 32, "bold"),
            bg='lightgray',
            fg='darkblue',
            justify=tk.CENTER
        )
        waiting_label.place(relx=0.5, rely=0.4, anchor=tk.CENTER)

        # Информация о папке
        folder_label = tk.Label(
            main_frame,
            text=f"Папка: {self.photos_folder}",
            font=("Arial", 18),
            bg='lightgray',
            fg='black',
            justify=tk.CENTER
        )
        folder_label.place(relx=0.5, rely=0.6, anchor=tk.CENTER)

        # Большая кнопка "Главное меню"
        menu_button = tk.Button(
            main_frame,
            text="Главное меню",
            command=self.back_to_menu,
            font=("Arial", 20),
            bg='lightblue',
            fg='black',
            width=20,
            height=2
        )
        menu_button.place(relx=0.5, rely=0.8, anchor=tk.CENTER)

    def create_photo_viewer(self):
        """Создает интерфейс для просмотра фотографий"""
        # Очищаем окно перед созданием новых виджетов
        for widget in self.root.winfo_children():
            widget.destroy()

        # Сбрасываем флаг режима ожидания
        self.is_waiting_mode = False

        # Фрейм для изображения (занимает большую часть окна)
        self.image_frame = tk.Frame(self.root, bg='black')
        self.image_frame.pack(fill=tk.BOTH, expand=True)

        # Метка для отображения изображения
        self.image_label = tk.Label(self.image_frame, bg='black')
        self.image_label.pack(expand=True, fill=tk.BOTH)

        # Фрейм для информации о фото
        self.info_frame = tk.Frame(self.root, bg='darkgray')
        self.info_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)

        # Метка с информацией о фото
        self.info_label = tk.Label(
            self.info_frame,
            text="Ожидание фото...",
            font=("Arial", 18),
            bg='darkgray',
            fg='white',
            justify=tk.CENTER
        )
        self.info_label.pack(pady=10)

        # Метка для отображения результата анализа
        self.analysis_result = tk.Label(
            self.info_frame,
            text="",
            font=("Arial", 18, "bold"),
            bg='darkgray',
            fg='white',
            justify=tk.CENTER
        )
        self.analysis_result.pack(pady=10)

        # Большая кнопка "Главное меню" - теперь она правильно работает
        self.menu_button = tk.Button(
            self.info_frame,
            text="Главное меню",
            command=self.back_to_menu,
            font=("Arial", 20),
            bg='lightblue',
            fg='black',
            width=20,
            height=2
        )
        self.menu_button.pack(pady=15)

        # Обработка изменения размера окна для автоматического масштабирования
        self.root.bind("<Configure>", self.on_window_resize)

    def start_auto_show(self):
        """Запускает автоматический показ фото каждые 2 секунды"""
        if self.auto_show_active:
            return

        self.auto_show_active = True
        print("Автоматический показ активирован")
        # Отменяем предыдущие запланированные задачи
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.show_next_photo()

    def stop_auto_show(self):
        """Останавливает автоматический показ фото"""
        self.auto_show_active = False
        print("Автоматический показ остановлен")
        # Отменяем запланированные задачи
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def analyze_defects(self, photo_path):
        """Анализирует фото на дефекты и возвращает результат"""
        # В реальном приложении здесь будет код анализа изображения
        # Для демонстрации используем детерминированный результат на основе имени файла
        # Это гарантирует, что для одного и того же файла результат всегда будет одинаковым

        # Используем хэш имени файла для детерминированного результата
        filename = os.path.basename(photo_path)
        file_hash = hash(filename) % 2  # 0 или 1

        if file_hash == 0:
            result = "дефект"
            color = 'red'
        else:
            result = "не дефект"
            color = 'green'

        # Имитация времени анализа
        time.sleep(1)

        return result, color

    def on_window_resize(self, event):
        """Обрабатывает изменение размера окна и перерисовывает изображение"""
        if hasattr(self, 'current_photo_path') and self.current_photo_path:
            # Перерисовываем текущее изображение с новым размером
            self.root.after(100, self.show_photo, self.current_photo_path)

    def toggle_fullscreen(self, event=None):
        """Переключает режим полного экрана"""
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes("-fullscreen", self.is_fullscreen)

        # Перерисовываем изображение для нового размера экрана
        if hasattr(self, 'current_photo_path') and self.current_photo_path:
            self.root.after(100, self.show_photo, self.current_photo_path)

    def show_next_photo(self):
        """Показывает следующее фото из очереди"""
        if not self.auto_show_active:
            return

        if self.pending_photos:
            photo_path = self.pending_photos.pop(0)
            self.show_photo(photo_path)

            # Планируем показ следующего фото через 2 секунды
            if self.auto_show_active and self.pending_photos:
                self.after_id = self.root.after(2000, self.show_next_photo)
            elif self.auto_show_active and not self.pending_photos:
                # Если фото закончились, показываем сообщение
                self.info_label.config(text="Ожидание добавления следующего объекта анализа")
                self.analysis_result.config(text="")
                self.stop_auto_show()
        else:
            # Нет фото для показа - показываем сообщение
            self.current_photo_path = None
            self.info_label.config(text="Ожидание добавления следующего объекта анализа")
            self.analysis_result.config(text="")
            self.stop_auto_show()

    def show_photo(self, photo_path):
        """Показывает указанное фото"""
        self.current_photo_path = photo_path

        try:
            # Открываем изображение
            image = Image.open(photo_path)

            # Получаем размеры экрана
            screen_width = self.root.winfo_width()
            screen_height = self.root.winfo_height()

            # Вычисляем максимальный размер с сохранением пропорций
            img_width, img_height = image.size

            # Учитываем место, занимаемое панелями управления
            control_height = 150
            max_width = screen_width - 20
            max_height = screen_height - control_height - 20

            # Если изображение больше доступного пространства, масштабируем его
            if img_width > max_width or img_height > max_height:
                # Вычисляем соотношение сторон
                ratio = min(max_width / img_width, max_height / img_height)
                new_width = int(img_width * ratio)
                new_height = int(img_height * ratio)

                # Масштабируем изображение
                image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)

            # Конвертируем для tkinter
            photo = ImageTk.PhotoImage(image)

            # Обновляем метку с изображением
            self.image_label.configure(image=photo)
            self.image_label.image = photo  # Сохраняем ссылку

            # Обновляем информацию о фото
            filename = os.path.basename(photo_path)
            self.info_label.config(text=f"Фото: {filename}")

            # Если фото уже анализировалось, показываем сохраненный результат
            if photo_path in self.analyzed_photos:
                result, color = self.analyzed_photos[photo_path]
                self.show_analysis_result(result, color)
            else:
                # Если фото еще не анализировалось, выполняем анализ
                self.perform_analysis(photo_path)

        except Exception as e:
            print(f"Ошибка при загрузке изображения {photo_path}: {str(e)}")
            # Показываем следующее фото через 2 секунды
            if self.auto_show_active and self.pending_photos:
                self.after_id = self.root.after(2000, self.show_next_photo)

    def perform_analysis(self, photo_path):
        """Выполняет анализ фото и показывает результат"""
        # Показываем сообщение о начале анализа
        self.analysis_result.config(text="Выполняется анализ...", fg='yellow')
        self.root.update()

        # Запускаем анализ
        def analyze():
            try:
                result, color = self.analyze_defects(photo_path)
                # Сохраняем результат анализа
                self.analyzed_photos[photo_path] = (result, color)
                self.root.after(0, self.show_analysis_result, result, color)
            except Exception as e:
                print(f"Ошибка при анализе фото: {str(e)}")
                self.root.after(0, self.show_analysis_error)

        # Имитируем асинхронный анализ
        self.after_id = self.root.after(100, analyze)

    def show_analysis_result(self, result, color):
        """Показывает результат анализа"""
        self.analysis_result.config(text=f"Результат анализа: {result}", fg=color, bg='darkgray')

    def show_analysis_error(self):
        """Показывает ошибку анализа"""
        self.analysis_result.config(text="Ошибка анализа", fg='red', bg='darkgray')

    def back_to_menu(self):
        """Возврат в главное меню"""
        print("Возврат в главное меню")
        # Останавливаем автоматический показ
        self.stop_auto_show()

        # Отвязываем обработчики
        self.root.unbind("<Configure>")

        # Сбрасываем состояние
        self.current_photo_path = None
        self.pending_photos = []
        self.is_waiting_mode = False
        self.auto_show_active = False

        # Просто пересоздаем главное меню
        self.create_widgets()
        self.load_photos_on_start()

    def __del__(self):
        """Останавливаем отслеживание при удалении объекта"""
        self.stop_file_monitoring()


def main():
    root = tk.Tk()
    app = PhotoViewer(root)

    # Обработка закрытия окна
    def on_closing():
        app.stop_file_monitoring()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()