"""Веб-сервер для Telegram Mini App со статистикой."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from tg_ai_admin.db.repository import Repository

app = FastAPI(title="Telegram Mini App - Stats")


@app.get("/", response_class=HTMLResponse)
async def stats_page(request: Request, user_id: int = 0) -> HTMLResponse:
    """Отобразить страницу мини-приложения с реальными каналами пользователя."""
    repo = Repository("tg_ai_admin.sqlite3")
    try:
        await repo.connect()
        channels = await repo.get_channels(user_id) if user_id else []
    except Exception:
        channels = []
    finally:
        await repo.close()

    if not channels:
        channels_html = """
        <div class="card" style="text-align: center; color: var(--tg-theme-hint-color, #707579);">
            <h3>У вас пока нет привязанных каналов</h3>
            <p>Добавьте бота администратором в свой канал, чтобы здесь появилась статистика.</p>
        </div>
        """
    else:
        cards = []
        for ch in channels:
            cards.append(
                f"""
                <div class="card">
                    <h3>📢 {ch.title}</h3>
                    <div class="stat-row"><span>Подписчиков:</span> <span class="stat-value">{ch.subscribers_count}</span></div>
                    <div class="stat-row"><span>Просмотров всего:</span> <span class="stat-value">{ch.total_views}</span></div>
                    <div class="stat-row"><span>Комментариев:</span> <span class="stat-value">{ch.total_comments}</span></div>
                </div>
                """
            )
        channels_html = "".join(cards)

    html_content = f"""
    <!DOCTYPE html>
    <html lang="ru">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Статистика каналов</title>
        <script src="https://telegram.org/js/telegram-web-app.js"></script>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
                background-color: var(--tg-theme-bg-color, #ffffff);
                color: var(--tg-theme-text-color, #000000);
                margin: 0;
                padding: 16px;
            }}
            .card {{
                background: var(--tg-theme-secondary-bg-color, #f4f4f5);
                border-radius: 12px;
                padding: 16px;
                margin-bottom: 12px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.05);
            }}
            h2 {{
                margin-top: 0;
                font-size: 20px;
                color: var(--tg-theme-button-color, #2481cc);
            }}
            .stat-row {{
                display: flex;
                justify-content: space-between;
                margin: 8px 0;
                font-size: 15px;
            }}
            .stat-value {{
                font-weight: bold;
            }}
        </style>
    </head>
    <body>
        <h2>📊 Статистика каналов</h2>
        <div id="stats-container">
            {channels_html}
        </div>

        <script>
            let tg = window.Telegram.WebApp;
            tg.expand();

            // Автоматически передаем user_id из Telegram WebApp при открытии
            if (tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) {{
                let userId = tg.initDataUnsafe.user.id;
                const urlParams = new URLSearchParams(window.location.search);
                if (!urlParams.has('user_id')) {{
                    window.location.search = '?user_id=' + userId;
                }}
            }}
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


