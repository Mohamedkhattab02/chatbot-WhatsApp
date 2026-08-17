# WhatsApp Chatbot — Python, LangChain, OpenAI

פרויקט מלא לבוט WhatsApp ללא n8n. הודעה נכנסת דרך webhook של Meta, נשלחת למודל OpenAI בעזרת LangChain, ונענית דרך WhatsApp Cloud API. לכל מספר טלפון נשמרת היסטוריית שיחה נפרדת.

## מה כלול

- FastAPI webhook עם אימות `hub.challenge` של Meta.
- בדיקת חתימת `X-Hub-Signature-256` בעזרת App Secret.
- LangChain + `ChatOpenAI` + זיכרון שיחה לפי מספר הטלפון.
- מניעת תשובה כפולה כאשר Meta שולחת webhook שוב.
- SQLite לפיתוח ו-PostgreSQL לפריסה ב-Render.
- פקודת `/reset` למחיקת היסטוריית המשתמש.
- פיצול אוטומטי של תשובות ארוכות למספר הודעות WhatsApp.
- הגבלת גישה למספרי טלפון מורשים, אם רוצים.

## 1. מה צריך לפתוח

1. חשבון ב-[OpenAI Platform](https://platform.openai.com/) ומפתח API עם חיוב פעיל.
2. אפליקציית Business ב-[Meta for Developers](https://developers.facebook.com/apps/) עם מוצר WhatsApp.
3. מספר הבדיקה של Meta או מספר WhatsApp Business שמחובר ל-Cloud API.

> התמונות של n8n מציגות OAuth ו-credentials של nodes. בפרויקט הזה לא משתמשים בהם. הקוד צריך Access Token, Phone Number ID, Verify Token ו-App Secret ישירות מ-Meta.

## 2. הרצה מקומית

נדרש Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

פתח את `.env` ומלא את כל הערכים המסומנים `REPLACE_ME`. לאחר מכן:

```powershell
uvicorn app.main:app --reload --port 8000
```

בדיקת תקינות:

```text
http://localhost:8000/health
```

כאשר הכול הוגדר, התוצאה צריכה להכיל `"status":"ok"`.

## 3. הסבר לכל משתנה

| משתנה | מאיפה מקבלים / מה ממלאים |
|---|---|
| `OPENAI_API_KEY` | מפתח סודי מ-OpenAI Platform |
| `OPENAI_MODEL` | ברירת מחדל: `gpt-5.4-mini`; אפשר להחליף למודל הזמין בחשבון |
| `SYSTEM_PROMPT` | התפקיד וההתנהגות הרצויים לבוט |
| `WHATSAPP_ACCESS_TOKEN` | Meta Developers → WhatsApp → API Setup. Token זמני מתאים לבדיקה בלבד |
| `WHATSAPP_PHONE_NUMBER_ID` | Phone number ID ב-API Setup; זה אינו מספר הטלפון |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp Business Account ID מ-API Setup; נשמר להגדרה עתידית |
| `WHATSAPP_VERIFY_TOKEN` | טקסט סודי שאתה ממציא ומזין גם ב-Meta בעת הגדרת ה-webhook |
| `META_APP_SECRET` | Meta Developers → App settings → Basic → App secret |
| `WHATSAPP_API_VERSION` | גרסת Graph API, ברירת מחדל `v23.0` |
| `DATABASE_URL` | מקומית נשאר SQLite; ב-Render מחובר אוטומטית ל-PostgreSQL |
| `ALLOWED_PHONE_NUMBERS` | אופציונלי; מספרים בינלאומיים ללא `+`, מופרדים בפסיק |

`WHATSAPP_BUSINESS_ACCOUNT_ID` אינו נדרש לבקשת השליחה עצמה, אך כדאי לשמור אותו. `Client ID` ו-`Client Secret` המופיעים בחיבור OAuth של n8n אינם משתני ההרצה של הבוט הזה.

## 4. חיבור webhook ב-Meta

בפיתוח מקומי צריך כתובת HTTPS ציבורית שמפנה ליציאה 8000, למשל באמצעות ngrok או Cloudflare Tunnel. כתובת ה-callback היא:

```text
https://YOUR-DOMAIN/webhook/whatsapp
```

ב-Meta Developers:

1. היכנס ל-WhatsApp → Configuration.
2. לחץ Configure/Edit ליד Webhook.
3. הדבק את כתובת ה-callback.
4. ב-Verify token הדבק בדיוק את `WHATSAPP_VERIFY_TOKEN` שב-`.env`.
5. לאחר האימות, בצע Subscribe לשדה `messages`.
6. שלח הודעת WhatsApp ממספר הבדיקה המורשה אל מספר הבדיקה של Meta.

אם משתמשים ב-Access Token זמני, הוא יפוג. לפרודקשן יש ליצור Meta System User, לתת לו הרשאות WhatsApp מתאימות ולייצר token קבוע בהתאם להגדרות העסק.

### בדיקה חיה עם מספר הבדיקה של Meta

בדוק תחילה את החיבורים בלי לשלוח הודעה:

```powershell
.\.dist\venv\Scripts\python.exe -m app.diagnostics
```

הפעל את השרת:

```powershell
.\.dist\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level info
```

בטרמינל נוסף פתח tunnel זמני לצורך הפיתוח:

```powershell
.\.dist\tools\cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:8000
```

העתק את כתובת `https://...trycloudflare.com` שמודפסת, הוסף לה `/webhook/whatsapp`, והגדר אותה כ-Callback URL ב-Meta. ה-Verify Token הוא הערך `WHATSAPP_VERIFY_TOKEN` מתוך `.env`. לאחר האימות ודא Subscribe לשדה `messages`.

כדי לראות את הלוג החי כאשר השרת מופעל ברקע:

```powershell
Get-Content .\.dist\logs\server.err.log -Wait -Tail 50
```

כעת שלח הודעת בדיקה ממסך Meta אל מספר ה-WhatsApp האישי המאומת שלך, ואז השב להודעה מהטלפון. התגובה נכנסת ל-webhook והבוט עונה ממספר הבדיקה של Meta.

## 5. העלאה ל-Render

הקובץ `render.yaml` מגדיר Web Service ו-PostgreSQL. אחרי שהקוד נמצא ב-GitHub/GitLab:

1. ב-Render בחר New → Blueprint וחבר את ה-repository.
2. Render יבקש את המשתנים שמסומנים `sync: false`; מלא אותם לפי `.env.example`.
3. המתן עד שהנתיב `/health` מחזיר שהשירות פעיל.
4. חזור ל-Meta ועדכן Callback URL לכתובת Render:

```text
https://YOUR-RENDER-SERVICE.onrender.com/webhook/whatsapp
```

5. השתמש באותו `WHATSAPP_VERIFY_TOKEN` שהוגדר ב-Render ולחץ Verify and save.
6. ודא שה-webhook רשום לשדה `messages`.

אין להוסיף ידנית משתנה `PORT`; Render מספק אותו והפקודה ב-`render.yaml` משתמשת בו.

> מסד PostgreSQL בתוכנית Free של Render פג לאחר 30 יום. זה מתאים לבדיקה ראשונית; לפני שימוש קבוע יש לשדרג את מסד הנתונים לתוכנית בתשלום. אם המסד פג, השירות לא יוכל לעלות עד לחיבור `DATABASE_URL` תקין.

## 6. בדיקות

```powershell
pytest -q
```

## תקלות נפוצות

- **Webhook verification failed** — ה-Verify Token ב-Meta שונה מהערך בסביבה.
- **401 Invalid webhook signature** — `META_APP_SECRET` אינו ה-App Secret של אותה אפליקציה.
- **הודעה נכנסת אך אין תשובה** — בדוק logs ב-Render; בדרך כלל Access Token פג, Phone Number ID שגוי, או אין יתרה/גישה למודל OpenAI.
- **הודעות לא מגיעות כלל** — ודא Subscribe לשדה `messages` ושהמספר השולח נוסף לרשימת מקבלי הבדיקה ב-Meta.
- **הבוט מתעלם ממספר מסוים** — בדוק את `ALLOWED_PHONE_NUMBERS`, או השאר אותו ריק.

## פרטיות ואבטחה

- אל תעלה `.env` ל-Git. הוא כבר מוחרג ב-`.gitignore`.
- השיחות נשמרות במסד הנתונים. לפני שימוש עם לקוחות, פרסם מדיניות פרטיות מתאימה וקבע מדיניות מחיקה.
- ב-Render שמור tokens ו-API keys כ-Secret environment variables.
- ברירת המחדל בודקת חתימת Meta. אין לכבות `VERIFY_WEBHOOK_SIGNATURE` בפרודקשן.
