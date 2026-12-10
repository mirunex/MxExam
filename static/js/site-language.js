(function () {
  'use strict';

  const dictionary = {
    'Site language': ['Saytın dili', 'Язык сайта'],
    'Username': ['İstifadəçi adı', 'Имя пользователя'],
    'Enter your username': ['İstifadəçi adınızı daxil edin', 'Введите имя пользователя'],
    'Remember me': ['Məni xatırla', 'Запомнить меня'],
    'Get help?': ['Kömək lazımdır?', 'Нужна помощь?'],
    'Get help': ['Kömək', 'Помощь'],
    'Sign In': ['Daxil ol', 'Войти'],
    'Powered by': ['Təqdim edir', 'При поддержке'],
    'Student Login': ['Tələbə girişi', 'Вход для ученика'],
    'Teacher Login': ['Müəllim girişi', 'Вход для преподавателя'],
    'Admin Login': ['Admin girişi', 'Вход администратора'],
    'Super Admin Login': ['Superadmin girişi', 'Вход суперадминистратора'],
    'Enter your account details to continue': ['Davam etmək üçün hesab məlumatlarınızı daxil edin', 'Введите данные аккаунта, чтобы продолжить'],
    'Welcome': ['Xoş gəlmisiniz', 'Добро пожаловать'],
    'back!': ['yenidən!', 'с возвращением!'],
    'YOUR LEARNING, IN FOCUS': ['ÖYRƏNMƏYİNİZƏ FOKUSLANIN', 'ВАШЕ ОБУЧЕНИЕ — В ФОКУСЕ'],
    'Take tests, solve coding problems': ['Testləri keçin, proqramlaşdırma tapşırıqlarını həll edin', 'Проходите тесты и решайте задачи по программированию'],
    'and achieve more.': ['və daha çox nailiyyət əldə edin.', 'и достигайте большего.'],
    'Multiple choice & theoretical tests': ['Test və nəzəri imtahanlar', 'Тесты и теоретические экзамены'],
    'Solve problems and build coding skills': ['Tapşırıqları həll edin və proqramlaşdırma bacarıqlarınızı artırın', 'Решайте задачи и развивайте навыки программирования'],
    'Track Your Progress': ['İrəliləyişinizi izləyin', 'Отслеживайте свой прогресс'],
    'Review your results and growth': ['Nəticələrinizi və inkişafınızı izləyin', 'Следите за результатами и прогрессом'],
    'WELCOME TO MXEXAM': ['MXEXAM-A XOŞ GƏLMİSİNİZ', 'ДОБРО ПОЖАЛОВАТЬ В MXEXAM'],
    'Student Login': ['Tələbə girişi', 'Вход для ученика'],
    'Teacher Login': ['Müəllim girişi', 'Вход для преподавателя'],
    'Admin Login': ['Admin girişi', 'Вход администратора'],
    'Super Admin Login': ['Superadmin girişi', 'Вход суперадминистратора'],
    'Enter your account details to continue': ['Davam etmək üçün hesab məlumatlarınızı daxil edin', 'Введите данные аккаунта, чтобы продолжить'],
    'Remember me': ['Məni xatırla', 'Запомнить меня'],
    'Get help?': ['Kömək lazımdır?', 'Нужна помощь?'],
    'Get help': ['Kömək', 'Помощь'],
    'Sign In': ['Daxil ol', 'Войти'],
    'or': ['və ya', 'или'],
    'Powered by': ['Təqdim edir', 'При поддержке'],
    'Show password': ['Şifrəni göstər', 'Показать пароль'],
    'Hide password': ['Şifrəni gizlət', 'Скрыть пароль'],
    'MxExam platform': ['MxExam platforması', 'Платформа MxExam'],
    'The username, password, or account type is incorrect.': ['İstifadəçi adı, şifrə və ya hesab növü yanlışdır.', 'Неверное имя пользователя, пароль или тип аккаунта.'],
    'MxExam — Student Login': ['MxExam — Tələbə girişi', 'MxExam — Вход для ученика'],
    'MxExam — Teacher Login': ['MxExam — Müəllim girişi', 'MxExam — Вход для преподавателя'],
    'MxExam — Admin Login': ['MxExam — Admin girişi', 'MxExam — Вход администратора'],
    'MxExam — Super Admin Login': ['MxExam — Superadmin girişi', 'MxExam — Вход суперадминистратора'],
    'Exams': ['İmtahanlar', 'Экзамены'], 'New exam': ['Yeni imtahan', 'Новый экзамен'],
    'MENU': ['MENYU', 'МЕНЮ'],
    'Results': ['Nəticələr', 'Результаты'],
    'Profile': ['Profil', 'Профиль'],
    'Need a help?': ['Kömək lazımdır?', 'Нужна помощь?'],
    'Coming soon': ['Tezliklə', 'Скоро'],
    'STUDENT WORKSPACE': ['TƏLƏBƏ PANELİ', 'КАБИНЕТ УЧЕНИКА'],
    'YOUR LEARNING SPACE': ['SİZİN TƏDRİS MƏKANINIZ', 'ВАШЕ ПРОСТРАНСТВО ОБУЧЕНИЯ'],
    'Welcome back,': ['Yenidən xoş gəldin,', 'С возвращением,'],
    'Pick up where you left off and keep moving forward.': ['Qaldığınız yerdən davam edin və irəliləyin.', 'Продолжайте с того места, где остановились.'],
    'Completed exams': ['Tamamlanmış imtahanlar', 'Завершённые экзамены'],
    'KEEP LEARNING': ['ÖYRƏNMƏYƏ DAVAM EDİN', 'ПРОДОЛЖАЙТЕ УЧИТЬСЯ'],
    'Exam list': ['İmtahan siyahısı', 'Список экзаменов'],
    'YOUR PERFORMANCE': ['NƏTİCƏLƏRİNİZ', 'ВАШИ РЕЗУЛЬТАТЫ'],
    'ACCOUNT DETAILS': ['HESAB MƏLUMATLARI', 'ДАННЫЕ АККАУНТА'],
    'No results yet': ['Hələ nəticə yoxdur', 'Результатов пока нет'],
    'Completed exam results will appear here.': ['Tamamladığınız imtahanların nəticələri burada görünəcək.', 'Результаты завершённых экзаменов появятся здесь.'],
    'Student account': ['Tələbə hesabı', 'Аккаунт ученика'],
    'First name': ['Ad', 'Имя'],
    'Last name': ['Soyad', 'Фамилия'],
    'Email': ['E-poçt', 'Эл. почта'],
    'Available': ['mövcud', 'доступно'],
    'No description provided.': ['Təsvir əlavə edilməyib.', 'Описание не добавлено.'],
    'There are no active exams right now.': ['Hazırda aktiv imtahan yoxdur.', 'Сейчас нет активных экзаменов.'],
    'Exam ended': ['İmtahan başa çatıb', 'Экзамен завершён'],
    'Groups': ['Qruplar', 'Группы'], 'Live monitoring': ['Canlı izləmə', 'Мониторинг'],
    'Log out': ['Çıxış', 'Выйти'], 'Teacher': ['Müəllim', 'Преподаватель'],
    'Student': ['Tələbə', 'Студент'], 'Admin': ['Administrator', 'Администратор'],
    'Dashboard': ['İdarə paneli', 'Панель управления'], 'Welcome': ['Xoş gəlmisiniz', 'Добро пожаловать'],
    'Welcome,': ['Xoş gəlmisiniz,', 'Добро пожаловать,'], 'Sign in': ['Daxil ol', 'Войти'],
    'Password': ['Şifrə', 'Пароль'],
    'Show': ['Göstər', 'Показать'], 'Hide': ['Gizlət', 'Скрыть'],
    'Test Exams': ['Test imtahanları', 'Тестовые экзамены'], 'Written Exams': ['Yazılı imtahanlar', 'Письменные экзамены'],
    'Coding Exams': ['Proqramlaşdırma imtahanları', 'Экзамены по программированию'],
    'Available exams': ['Mövcud imtahanlar', 'Доступные экзамены'],
    'Start exam': ['İmtahana başla', 'Начать экзамен'], 'Finish exam': ['İmtahanı bitir', 'Завершить экзамен'],
    'Start': ['Başlama', 'Начало'], 'End': ['Bitmə', 'Окончание'], 'Starts in': ['Başlamasına qalıb', 'До начала'],
    'Ended': ['Bitib', 'Завершён'], 'Result:': ['Nəticə:', 'Результат:'],
    'Total students': ['Ümumi tələbə sayı', 'Всего студентов'], 'Participated': ['İştirak edib', 'Участвовали'],
    'Average score': ['Orta bal', 'Средний балл'], 'Maximum score': ['Maksimum bal', 'Максимальный балл'],
    'Minimum score': ['Minimum bal', 'Минимальный балл'], 'Assigned to this exam': ['Bu imtahana təyin olunub', 'Назначены на экзамен'],
    'Started the exam': ['İmtahana başladı', 'Начал экзамен'], 'Submitted exams': ['Təhvil verilmiş imtahanlar', 'Сданные экзамены'],
    'Highest result': ['Ən yüksək nəticə', 'Наивысший результат'], 'Lowest result': ['Ən aşağı nəticə', 'Наименьший результат'],
    'Student': ['Tələbə', 'Студент'], 'Status': ['Status', 'Статус'], 'Started': ['Başlayıb', 'Начал'],
    'Last login': ['Son giriş', 'Последний вход'], 'Warnings': ['Xəbərdarlıqlar', 'Предупреждения'],
    'Active': ['Aktiv', 'Активен'], 'Blocked': ['Bloklanıb', 'Заблокирован'],
    'Submissions': ['Göndərişlər', 'Отправки'], 'Score': ['Bal', 'Баллы'], 'Submitted': ['Təhvil verilib', 'Сдано'],
    'Actions': ['Əməliyyatlar', 'Действия'], 'Online': ['Onlayn', 'В сети'], 'Offline': ['Oflayn', 'Не в сети'],
    'Not started': ['Başlamayıb', 'Не начат'], 'Activity history': ['Fəaliyyət tarixçəsi', 'История действий'],
    'Submission history': ['Göndəriş tarixçəsi', 'История отправок'], 'Reset warnings': ['Xəbərdarlıqları sıfırla', 'Сбросить предупреждения'],
    'Student details': ['Tələbə məlumatları', 'Данные студента'], 'Review result': ['Nəticəyə bax', 'Проверить результат'],
    'Reset result': ['Nəticəni sıfırla', 'Сбросить результат'], 'Download Excel results': ['Excel nəticələrini endir', 'Скачать результаты Excel'],
    'No activity has been recorded yet.': ['Hələ fəaliyyət qeydə alınmayıb.', 'Действия пока не зарегистрированы.'],
    'No submissions have been recorded yet.': ['Hələ göndəriş qeydə alınmayıb.', 'Отправок пока нет.'],
    'No students are assigned to this exam.': ['Bu imtahana tələbə təyin edilməyib.', 'На этот экзамен не назначены студенты.'],
    'Details': ['Ətraflı', 'Подробнее'], 'Review': ['Yoxla', 'Проверить'], 'Back': ['Geri', 'Назад'],
    'Cancel': ['Ləğv et', 'Отмена'], 'Save': ['Yadda saxla', 'Сохранить'], 'Edit': ['Redaktə et', 'Изменить'],
    'Delete': ['Sil', 'Удалить'], 'Create': ['Yarat', 'Создать'], 'Search': ['Axtar', 'Поиск'],
    'Filter': ['Filtr', 'Фильтр'], 'Close': ['Bağla', 'Закрыть'], 'Download': ['Endir', 'Скачать'],
    'Upload': ['Yüklə', 'Загрузить'], 'Import': ['İdxal et', 'Импортировать'], 'Export': ['Xaric et', 'Экспортировать'],
    'Name': ['Ad', 'Название'], 'Title': ['Başlıq', 'Название'], 'Description': ['Təsvir', 'Описание'],
    'Groups': ['Qruplar', 'Группы'], 'Students': ['Tələbələr', 'Студенты'], 'Teachers': ['Müəllimlər', 'Преподаватели'],
    'Create exam': ['İmtahan yarat', 'Создать экзамен'], 'Exam name': ['İmtahanın adı', 'Название экзамена'],
    'Exam type': ['İmtahan növü', 'Тип экзамена'], 'Duration': ['Müddət', 'Длительность'],
    'Maximum score': ['Maksimum bal', 'Максимальный балл'], 'Maximum warnings': ['Xəbərdarlıq limiti', 'Лимит предупреждений'],
    'Questions per student': ['Tələbəyə düşən sual sayı', 'Вопросов на студента'], 'Allowed languages': ['İcazə verilən dillər', 'Разрешённые языки'],
    'Start time': ['Başlama vaxtı', 'Время начала'], 'End time': ['Bitmə vaxtı', 'Время окончания'],
    'Choose file': ['Fayl seç', 'Выбрать файл'], 'Upload file': ['Faylı yüklə', 'Загрузить файл'],
    'Select a group': ['Qrup seçin', 'Выберите группу'], 'Select students': ['Tələbələri seçin', 'Выберите студентов'],
    'No exams are available.': ['Mövcud imtahan yoxdur.', 'Нет доступных экзаменов.'],
    'There are no active exams right now.': ['Hazırda aktiv imtahan yoxdur.', 'Сейчас нет активных экзаменов.'],
    'Time remaining': ['Qalan vaxt', 'Оставшееся время'], 'Answered': ['Cavablandırılıb', 'Отвечено'],
    'Questions': ['Suallar', 'Вопросы'], 'Problem': ['Tapşırıq', 'Задача'], 'Language': ['Dil', 'Язык'],
    'Run public tests': ['Açıq testləri yoxla', 'Запустить открытые тесты'], 'Submit task': ['Tapşırığı göndər', 'Отправить задачу'],
    'Reset code': ['Kodu sıfırla', 'Сбросить код'], 'Finish': ['Bitir', 'Завершить'],
    'Results will appear here.': ['Nəticələr burada görünəcək.', 'Результаты появятся здесь.'],
    'This task is submitted.': ['Bu tapşırıq göndərilib.', 'Задача отправлена.'],
    'No description provided.': ['Təsvir verilməyib.', 'Описание не указано.'],
    'No students found.': ['Tələbə tapılmadı.', 'Студенты не найдены.'],
    'No groups found.': ['Qrup tapılmadı.', 'Группы не найдены.'],
    'Student participation, scores and histories': ['Tələbə iştirakı, ballar və tarixçə', 'Участие студентов, баллы и история'],
    'Exam results': ['İmtahan nəticələri', 'Результаты экзамена'], 'Student results': ['Tələbə nəticələri', 'Результаты студентов'],
    'Choose an exam': ['İmtahan seçin', 'Выберите экзамен'], 'Select a task to solve': ['Həll etmək üçün tapşırıq seçin', 'Выберите задачу'],
    'Code language': ['Proqramlaşdırma dili', 'Язык программирования'], 'Statement:': ['Tapşırıq:', 'Условие:'],
    'No activity recorded.': ['Fəaliyyət qeydə alınmayıb.', 'Действия не зарегистрированы.'],
    'No submissions recorded.': ['Göndəriş qeydə alınmayıb.', 'Отправки не зарегистрированы.'],
    'Select language': ['Dil seçin', 'Выберите язык'], 'Azerbaijani': ['Azərbaycan dili', 'Азербайджанский'],
    'English': ['İngilis dili', 'Английский'], 'Russian': ['Rus dili', 'Русский'],
    'Site language selector': ['Saytın dili', 'Язык сайта'],
    'Exam': ['İmtahan', 'Экзамен'], 'Student information': ['Tələbə məlumatları', 'Информация о студенте'],
    'Solved': ['Həll edilib', 'Решено'], 'Problem resets': ['Tapşırıq sıfırlamaları', 'Сбросы задач'],
    'Problem-list resets': ['Tapşırıq siyahısının sıfırlanması', 'Сбросы списка задач'],
    'Notifications': ['Bildirişlər', 'Уведомления'], 'Select a task to solve': ['Həll etmək üçün tapşırıq seçin', 'Выберите задачу'],
    'Reset problem list': ['Tapşırıq siyahısını yenilə', 'Обновить список задач'],
    'Random problems · same score groups · score restarts': ['Bütün suallardan təsadüfi seçim · bal bölgüsü saxlanır · bal yenidən hesablanır', 'Случайный выбор из всех задач · группы баллов сохраняются · подсчёт начинается заново'],
    'Task details': ['Tapşırığın detalları', 'Описание задачи'], 'Statement:': ['Tapşırıq mətni:', 'Условие:'],
    'Sample input': ['Nümunə giriş', 'Пример входных данных'], 'Expected output': ['Gözlənilən çıxış', 'Ожидаемый результат'],
    '(no input)': ['(giriş yoxdur)', '(нет входных данных)'], 'No tasks have been added to this exam.': ['Bu imtahana tapşırıq əlavə edilməyib.', 'В экзамен не добавлены задачи.'],
    'Reset limit reached': ['Sıfırlama limitinə çatılıb', 'Достигнут лимит сбросов'],
    'Run public tests': ['Açıq testləri yoxla', 'Запустить открытые тесты'],
    'Submit task': ['Tapşırığı göndər', 'Отправить задачу'], 'Reset code': ['Kodu sıfırla', 'Сбросить код'],
    'Problem statement language': ['Tapşırıq mətninin dili', 'Язык условия'],
    'Could not connect to the server.': ['Serverə qoşulmaq mümkün olmadı.', 'Не удалось подключиться к серверу.'],
    'Could not save the selected language.': ['Seçilmiş dili yadda saxlamaq mümkün olmadı.', 'Не удалось сохранить выбранный язык.'],
    'Results will appear here.': ['Nəticələr burada görünəcək.', 'Здесь появятся результаты.'],
    'Running...': ['İcra olunur...', 'Выполняется...'], 'Checking your submission...': ['Göndəriş yoxlanılır...', 'Проверяется отправка...'],
    'Accepted': ['Qəbul edildi', 'Принято'], 'Wrong answer': ['Yanlış cavab', 'Неверный ответ'], 'Correct the failed tests and submit again.': ['Keçməyən testləri düzəldib yenidən göndər.', 'Исправьте ошибки и отправьте повторно.'], 'No hidden tests are configured for this task.': ['Bu tapşırıq üçün gizli test yoxdur.', 'Для этой задачи нет скрытых тестов.'],
    'Full compiler / runtime error': ['Tam kompilyator / icra xətası', 'Полная ошибка компилятора / выполнения'],
    'The diagnostic was very long and has been shortened.': ['Xəta məlumatı çox uzun olduğuna görə qısaldılıb.', 'Сообщение об ошибке слишком длинное и сокращено.'],
    'The server did not include the full compiler message. Restart the Django server and hard-refresh this page.': ['Server kompilyatorun tam mesajını göndərmədi. Django serverini yenidən başladıb səhifəni tam yenilə.', 'Сервер не передал полное сообщение компилятора. Перезапустите Django и обновите страницу.'],
    'Hidden test': ['Gizli test', 'Скрытый тест'], 'Reason': ['Səbəb', 'Причина'],
    'The hidden test did not pass.': ['Gizli test keçmədi.', 'Скрытый тест не пройден.'],
    'Not returned by the server': ['Server cavab qaytarmadı', 'Сервер не вернул результат'], '(empty)': ['(boş)', '(пусто)'],
    '5 minutes remaining.': ['5 dəqiqə qalıb.', 'Осталось 5 минут.'],
    'The exam has started. Good luck!': ['İmtahan başladı. Uğurlar!', 'Экзамен начался. Удачи!'],
    'Are you sure you want to finish the exam? Unsubmitted tasks will be graded using their current code.': ['İmtahanı bitirmək istədiyinizə əminsiniz? Göndərilməyən tapşırıqlar hazırkı kodla qiymətləndiriləcək.', 'Вы уверены, что хотите завершить экзамен? Ненаправленные задачи будут оценены по текущему коду.'],
    'Reset this task code to its initial version?': ['Bu tapşırığın kodunu ilkin vəziyyətinə qaytarmaq istəyirsiniz?', 'Сбросить код этой задачи до исходного состояния?'],
    'Reset the problem list? Your current-round score will be cleared, and a random list will be selected from all problems while keeping the same count in each score group.': ['Tapşırıq siyahısı sıfırlansın? Cari raundun balı silinəcək, bütün suallardan hər bal qrupu üzrə eyni sayda sual təsadüfi seçiləcək.', 'Сбросить список задач? Баллы текущего раунда будут обнулены, случайные задачи будут выбраны из всего набора с сохранением количества в каждой группе баллов.'],
    'Could not reset the problem list.': ['Tapşırıq siyahısını yeniləmək mümkün olmadı.', 'Не удалось обновить список задач.'],
    'Exam': ['İmtahan', 'Экзамен'], 'Student information': ['Tələbə məlumatları', 'Информация о студенте'],
    'Solved': ['Həll edilib', 'Решено'], 'Problem resets': ['Siyahı sıfırlamaları', 'Сбросы списка'],
    'Problem-list resets': ['Siyahı sıfırlamaları', 'Сбросы списка'], 'Notifications': ['Bildirişlər', 'Уведомления'],
    'Reset problem list': ['Siyahını sıfırla', 'Сбросить список'],
    'Random problems · same score groups · score restarts': ['Bütün suallardan təsadüfi seçim · bal bölgüsü saxlanır · bal sıfırlanır', 'Случайный выбор из всех задач · группы баллов сохраняются · баллы обнуляются'],
    'Task details': ['Tapşırığın detalları', 'Описание задачи'], 'Sample input': ['Nümunə giriş', 'Пример входных данных'],
    'Expected output': ['Gözlənilən çıxış', 'Ожидаемый результат'], '(no input)': ['(giriş yoxdur)', '(нет входных данных)'],
    'No tasks have been added to this exam.': ['Bu imtahana tapşırıq əlavə edilməyib.', 'В экзамен не добавлены задачи.'],
    'Reset limit reached': ['Sıfırlama limitinə çatılıb', 'Достигнут лимит сбросов'],
    'Reset code': ['Kodu sıfırla', 'Сбросить код'], 'Run public tests': ['Açıq testləri yoxla', 'Запустить открытые тесты'],
    'Submit task': ['Tapşırığı göndər', 'Отправить задачу'], 'Input': ['Giriş', 'Входные данные'], 'Your output': ['Sənin çıxışın', 'Ваш вывод'], 'Running...': ['İcra olunur...', 'Выполняется...'],
    'Checking your submission...': ['Göndəriş yoxlanılır...', 'Проверяется отправка...'],
    'Could not connect to the server.': ['Serverə qoşulmaq mümkün olmadı.', 'Не удалось подключиться к серверу.'],
    'Could not save the selected language.': ['Seçilmiş dili yadda saxlamaq mümkün olmadı.', 'Не удалось сохранить выбранный язык.'],
    'Accepted': ['Qəbul edildi', 'Принято'], 'Wrong answer': ['Yanlış cavab', 'Неверный ответ'], 'Correct the failed tests and submit again.': ['Keçməyən testləri düzəldib yenidən göndər.', 'Исправьте ошибки и отправьте повторно.'], 'No hidden tests are configured for this task.': ['Bu tapşırıq üçün gizli test yoxdur.', 'Для этой задачи нет скрытых тестов.'],
    'Full compiler / runtime error': ['Kompilyator / icra xətasının tam mətni', 'Полная ошибка компилятора / выполнения'],
    'Not returned by the server': ['Server cavab qaytarmadı', 'Сервер не вернул результат'], '(empty)': ['(boş)', '(пусто)'],
    'The diagnostic was very long and has been shortened.': ['Xəta mətni uzun olduğuna görə qısaldılıb.', 'Диагностика слишком длинная и сокращена.'],
    'The server did not include the full compiler message. Restart the Django server and hard-refresh this page.': ['Server tam kompilyator mesajını qaytarmadı. Django serverini yenidən başladıb səhifəni tam yenilə.', 'Сервер не вернул полное сообщение компилятора. Перезапустите Django и полностью обновите страницу.'],
    'Hidden test': ['Gizli test', 'Скрытый тест'], 'Reason': ['Səbəb', 'Причина'], 'The hidden test did not pass.': ['Gizli test keçmədi.', 'Скрытый тест не пройден.'],
    '5 minutes remaining.': ['5 dəqiqə qalıb.', 'Осталось 5 минут.'], 'The exam has started. Good luck!': ['İmtahan başladı. Uğurlar!', 'Экзамен начался. Удачи!'],
    'Reset this task code to its initial version?': ['Tapşırıq kodu ilkin vəziyyətinə qaytarılsın?', 'Сбросить код задачи до исходного состояния?'],
    'Problem statement language': ['Tapşırıq mətninin dili', 'Язык условия'],
    'Statement:': ['Tapşırıq mətni:', 'Условие:'],
    'Are you sure you want to finish the exam? Unsubmitted tasks will be graded using their current code.': ['İmtahanı bitirmək istədiyinizə əminsiniz? Göndərilməyən tapşırıqlar hazırkı kodla qiymətləndiriləcək.', 'Завершить экзамен? Ненаправленные задачи будут оценены по текущему коду.']
  };

  const selectors = Array.from(document.querySelectorAll('.mx-site-language'));
  if (!selectors.length) return;
  const originalDocumentTitle = document.title;
  let currentLanguage = localStorage.getItem('mxexam-site-language') || 'az';
  if (!['az', 'en', 'ru'].includes(currentLanguage)) currentLanguage = 'az';

  function rememberOriginal(node) {
    if (node.__mxOriginalText === undefined) node.__mxOriginalText = node.nodeValue;
    return node.__mxOriginalText;
  }

  function translateText(node) {
    if (node.parentElement && node.parentElement.closest('.task-desc, .dd, #taskSelect, .box pre, .task-code')) return;
    const original = rememberOriginal(node);
    const key = original.trim().replace(/\s+/g, ' ');
    let translated;
    const studentWelcome = key.match(/^Welcome back, (.+)!$/);
    const availableCount = key.match(/^(\d+) available$/);
    const examStart = key.match(/^Start: (.*)$/);
    const examEnd = key.match(/^End: (.*)$/);
    const warningLimit = key.match(/^⚠️ Maximum warnings: (\d+)$/);
    const problemResets = key.match(/^↻ Problem-list resets: (\d+)$/);
    const resultScore = key.match(/^Result: (.+)$/);
    const publicTests = key.match(/^Public test cases passed: (\d+) \/ (\d+)( ✓)?$/);
    const hiddenTest = key.match(/^Hidden test (\d+)$/);
    const testCase = key.match(/^Test case (\d+)$/);
    const warning = key.match(/^Warning (\d+\/\d+): (.*)$/);
    const submissionTitle = key.match(/^Task (\d+): (.*) — this submission passed (\d+) \/ (\d+) hidden tests$/);
    const hiddenPassed = key.match(/^All hidden tests passed \((\d+) \/ (\d+)\)\. Full task score\.(.*)$/);
    const hiddenProgress = key.match(/^Passed (\d+) \/ (\d+) hidden tests\.(.*)$/);
    if (currentLanguage === 'az' && availableCount) translated = `${availableCount[1]} mövcud`;
    else if (currentLanguage === 'ru' && availableCount) translated = `${availableCount[1]} доступно`;
    else if (currentLanguage === 'az' && examStart) translated = `Başlanğıc: ${examStart[1]}`;
    else if (currentLanguage === 'ru' && examStart) translated = `Начало: ${examStart[1]}`;
    else if (currentLanguage === 'az' && examEnd) translated = `Bitmə: ${examEnd[1]}`;
    else if (currentLanguage === 'ru' && examEnd) translated = `Окончание: ${examEnd[1]}`;
    else if (currentLanguage === 'az' && warningLimit) translated = `Xəbərdarlıq limiti: ${warningLimit[1]}`;
    else if (currentLanguage === 'ru' && warningLimit) translated = `Лимит предупреждений: ${warningLimit[1]}`;
    else if (currentLanguage === 'az' && problemResets) translated = `Sıfırlama limiti: ${problemResets[1]}`;
    else if (currentLanguage === 'ru' && problemResets) translated = `Лимит сбросов: ${problemResets[1]}`;
    else if (currentLanguage === 'az' && resultScore) translated = `Nəticə: ${resultScore[1]}`;
    else if (currentLanguage === 'ru' && resultScore) translated = `Результат: ${resultScore[1]}`;
    else if (studentWelcome && currentLanguage === 'az') translated = `Yenidən xoş gəldin, ${studentWelcome[1]}!`;
    else if (studentWelcome && currentLanguage === 'ru') translated = `С возвращением, ${studentWelcome[1]}!`;
    else if (studentWelcome) translated = key;
    else if (currentLanguage === 'en' && (publicTests || hiddenTest || testCase || warning || submissionTitle || hiddenPassed || hiddenProgress)) translated = key;
    else if (currentLanguage === 'az' && publicTests) translated = `Açıq testlər: ${publicTests[1]} / ${publicTests[2]} keçdi${publicTests[3] || ''}`;
    else if (currentLanguage === 'ru' && publicTests) translated = `Открытые тесты пройдены: ${publicTests[1]} / ${publicTests[2]}${publicTests[3] || ''}`;
    else if (currentLanguage === 'az' && hiddenTest) translated = `Gizli test ${hiddenTest[1]}`;
    else if (currentLanguage === 'ru' && hiddenTest) translated = `Скрытый тест ${hiddenTest[1]}`;
    else if (currentLanguage === 'az' && testCase) translated = `Test nümunəsi ${testCase[1]}`;
    else if (currentLanguage === 'ru' && testCase) translated = `Тест ${testCase[1]}`;
    else if (currentLanguage === 'az' && warning) translated = `Xəbərdarlıq ${warning[1]}: ${warning[2]}`;
    else if (currentLanguage === 'ru' && warning) translated = `Предупреждение ${warning[1]}: ${warning[2]}`;
    else if (currentLanguage === 'az' && submissionTitle) translated = `${submissionTitle[1]}-ci tapşırıq: ${submissionTitle[2]} — göndəriş ${submissionTitle[3]} / ${submissionTitle[4]} gizli testdən keçdi`;
    else if (currentLanguage === 'ru' && submissionTitle) translated = `Задача ${submissionTitle[1]}: ${submissionTitle[2]} — отправка прошла скрытые тесты: ${submissionTitle[3]} / ${submissionTitle[4]}`;
    else if (currentLanguage === 'az' && hiddenPassed) translated = `Bütün gizli testlər keçildi (${hiddenPassed[1]} / ${hiddenPassed[2]}). Tapşırıq üçün tam bal.${hiddenPassed[3]}`;
    else if (currentLanguage === 'ru' && hiddenPassed) translated = `Все скрытые тесты пройдены (${hiddenPassed[1]} / ${hiddenPassed[2]}). Полный балл за задачу.${hiddenPassed[3]}`;
    else if (currentLanguage === 'az' && hiddenProgress) translated = `${hiddenProgress[1]} / ${hiddenProgress[2]} gizli test keçildi.${hiddenProgress[3]}`;
    else if (currentLanguage === 'ru' && hiddenProgress) translated = `Пройдено скрытых тестов: ${hiddenProgress[1]} / ${hiddenProgress[2]}.${hiddenProgress[3]}`;
    else {
      const entry = dictionary[key];
      if (!entry) {
        if (currentLanguage === 'en') node.nodeValue = original;
        return;
      }
      translated = currentLanguage === 'en' ? key : entry[currentLanguage === 'az' ? 0 : 1];
    }
    const leading = original.match(/^\s*/)[0];
    const trailing = original.match(/\s*$/)[0];
    node.nodeValue = leading + translated + trailing;
  }

  function translateAttributes(element) {
    ['placeholder', 'title', 'aria-label'].forEach(attribute => {
      if (!element.hasAttribute(attribute)) return;
      const originalKey = 'mxOriginal' + attribute.replace(/(^|-)(.)/g, (_, _dash, char) => char.toUpperCase());
      if (!element.dataset[originalKey]) element.dataset[originalKey] = element.getAttribute(attribute);
      const key = element.dataset[originalKey].trim();
      const entry = dictionary[key];
      if (entry) element.setAttribute(attribute, currentLanguage === 'en' ? key : entry[currentLanguage === 'az' ? 0 : 1]);
    });
  }

  function translateTree(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|CODE|PRE)$/.test(parent.tagName)) return NodeFilter.FILTER_REJECT;
        return node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      }
    });
    let node;
    while ((node = walker.nextNode())) translateText(node);
    if (root.nodeType === Node.ELEMENT_NODE) {
      translateAttributes(root);
      root.querySelectorAll('*').forEach(translateAttributes);
    }
  }

  function translateLoginGreeting(language) {
    const prefix = document.querySelector('[data-login-welcome-prefix]');
    const accent = document.querySelector('[data-login-welcome-accent]');
    if (!prefix || !accent) return;
    const greeting = {
      en: ['Welcome', 'back!'],
      az: ['Yenidən', 'xoş gəlmisiniz!'],
      ru: ['С возвращением', '!']
    }[language] || ['Welcome', 'back!'];
    prefix.textContent = greeting[0];
    accent.textContent = greeting[1];
  }
  function setLanguage(language) {
    currentLanguage = language;
    localStorage.setItem('mxexam-site-language', language);
    selectors.forEach(selector => selector.querySelectorAll('[data-site-language]').forEach(button => {
      const active = button.dataset.siteLanguage === language;
      button.setAttribute('aria-pressed', String(active));
      button.classList.toggle('is-active', active);
    }));
    document.documentElement.lang = language;
    translateTree(document.body);
    translateLoginGreeting(language);
    const titleTranslation = dictionary[originalDocumentTitle];
    document.title = language === 'en' ? originalDocumentTitle : (titleTranslation ? titleTranslation[language === 'az' ? 0 : 1] : originalDocumentTitle);
    document.dispatchEvent(new CustomEvent('mxexam:language-change', { detail: { language } }));
  }

  selectors.forEach(selector => selector.addEventListener('click', event => {
    const button = event.target.closest('[data-site-language]');
    if (button) setLanguage(button.dataset.siteLanguage);
  }));
  translateTree(document.body);
  setLanguage(currentLanguage);

  new MutationObserver(records => {
    records.forEach(record => {
      record.addedNodes.forEach(node => {
        if (node.nodeType === Node.TEXT_NODE) translateText(node);
        else if (node.nodeType === Node.ELEMENT_NODE) translateTree(node);
      });
    });
  }).observe(document.body, { childList: true, subtree: true });
})();
