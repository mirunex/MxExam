(function () {
  'use strict';

  const dictionary = {
    'Site language': ['Saytın dili', 'Язык сайта'],
    'Exams': ['İmtahanlar', 'Экзамены'], 'New exam': ['Yeni imtahan', 'Новый экзамен'],
    'Groups': ['Qruplar', 'Группы'], 'Live monitoring': ['Canlı izləmə', 'Мониторинг'],
    'Log out': ['Çıxış', 'Выйти'], 'Teacher': ['Müəllim', 'Преподаватель'],
    'Student': ['Tələbə', 'Студент'], 'Admin': ['Administrator', 'Администратор'],
    'Dashboard': ['İdarə paneli', 'Панель управления'], 'Welcome': ['Xoş gəlmisiniz', 'Добро пожаловать'],
    'Welcome,': ['Xoş gəlmisiniz,', 'Добро пожаловать,'], 'Sign in': ['Daxil ol', 'Войти'],
    'Username': ['İstifadəçi adı', 'Имя пользователя'], 'Password': ['Şifrə', 'Пароль'],
    'Enter your username': ['İstifadəçi adınızı daxil edin', 'Введите имя пользователя'],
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
    'English': ['İngilis dili', 'Английский'], 'Russian': ['Rus dili', 'Русский']
  };

  const selector = document.getElementById('mxSiteLanguage');
  if (!selector) return;
  let currentLanguage = localStorage.getItem('mxexam-site-language') || 'az';
  if (!['az', 'en', 'ru'].includes(currentLanguage)) currentLanguage = 'az';

  function rememberOriginal(node) {
    if (node.__mxOriginalText === undefined) node.__mxOriginalText = node.nodeValue;
    return node.__mxOriginalText;
  }

  function translateText(node) {
    const original = rememberOriginal(node);
    const key = original.trim().replace(/\s+/g, ' ');
    const entry = dictionary[key];
    if (!entry) return;
    const translated = currentLanguage === 'en' ? key : entry[currentLanguage === 'az' ? 0 : 1];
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

  function setLanguage(language) {
    currentLanguage = language;
    localStorage.setItem('mxexam-site-language', language);
    document.documentElement.lang = language;
    translateTree(document.body);
    document.dispatchEvent(new CustomEvent('mxexam:language-change', { detail: { language } }));
  }

  selector.value = currentLanguage;
  selector.addEventListener('change', () => setLanguage(selector.value));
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
