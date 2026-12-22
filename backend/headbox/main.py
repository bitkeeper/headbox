# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

import argparse
from settings import VERSION, UI_DIR, PORT

# the options first: the command line tools (--download-rooms, --restore-base-capture) don't need the server
if __name__ == '__main__':
    _parser = argparse.ArgumentParser(description='Headbox backend: socket.io and the UI on one port')
    _parser.add_argument('--version', action='version', version=f'headbox {VERSION}')
    _parser.add_argument('--download-rooms', action='store_true',
                         help='download the missing room files of rooms.yml to HEADBOX_COEFFS_DIR/rooms once, make '
                              'the files of the other sample rates (HEADBOX_ROOM_RATES) with sox and exit (no '
                              'server): exit code 0 when no room file is missing afterwards, else 1')
    _parser.add_argument('--restore-base-capture', action='store_true',
                         help='put the base capture back in HEADBOX_CDSP_CONFIG when an Alsa source\'s is still in '
                              'it and exit (no server; the package\'s prerm): exit code 0 when the base capture is '
                              'in it afterwards, else 1')
    _args = _parser.parse_args()
    if _args.restore_base_capture:
        import logging
        import sys
        from sources import restore_base_cli
        logging.basicConfig(level=logging.INFO)
        sys.exit(restore_base_cli())
    if _args.download_rooms:
        import sys
        from roomfiles import download_rooms_cli
        sys.exit(download_rooms_cli())

from aiohttp import web  # noqa: E402
import asyncio  # noqa: E402
import socketio  # noqa: E402
import logging  # noqa: E402
from contextlib import suppress  # noqa: E402
from typing import Awaitable, Callable  # noqa: E402

# before the first log call: that configures logging at WARNING when nothing is configured yet (basicConfig is
# then a no-op). The state and the yml files are loaded later, by create_handler
logging.basicConfig(level=logging.INFO)

from eventhandlers import SioEventHandler, create_handler  # noqa: E402

logger = logging.getLogger(__name__)

# how long a stop waits for the open requests, twice: for them to end, then for them to end after their cancel.
# A connected ui's socket.io websocket never ends by itself, and aiohttp drops what the client sends once the stop
# has begun, so a graceful close can't work: with aiohttp's default (60 s) every stop with a ui connected took
# 45 to 60 s. The ui sees a 'transport close' and reconnects by itself when the backend is back
SHUTDOWN_TIMEOUT_S = 1.0


class Application:

    def __init__(self):
        self.app: web.Application | None = None
        self.sio: socketio.AsyncServer | None = None
        self.sio_handlers: SioEventHandler | None = None

    def init_app(self) -> web.Application:
        self.sio = socketio.AsyncServer(async_mode='aiohttp', cors_allowed_origins='*')
        self.sio_handlers = create_handler(self.sio)

        self.app = web.Application()
        self.sio.attach(self.app, socketio_path='/ws/socket.io')

        index_html = UI_DIR / 'index.html'

        async def index(request: web.Request) -> web.StreamResponse:
            if index_html.is_file():
                # no-cache: a reload after a deployment always gets the new index.html with the new asset
                # names; the assets themselves have a hash in their names and may be cached
                return web.FileResponse(index_html, headers={'Cache-Control': 'no-cache'})
            return web.Response(text="Socket.IO server is running!", content_type="text/plain")

        self.app.router.add_get('/', index)
        if UI_DIR.is_dir():
            self.app.router.add_static('/', UI_DIR)
        else:
            logger.warning("UI build not found at %s, only serving socket.io", UI_DIR)

        def background(name: str, run: Callable[[], Awaitable[None]]):
            """ a task that runs while the app runs, cancelled at the stop """
            async def ctx(_app: web.Application):
                task = asyncio.create_task(run(), name=name)
                yield
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            return ctx

        async def store_on_shutdown(_app: web.Application):
            # a stop (SIGTERM from systemd) within STORE_DELAY_S of the last change: the change is written
            await self.sio_handlers.store_pending()

        handlers = self.sio_handlers
        # the jsonpath expressions of an apply parsed once, so the first apply isn't slow
        self.app.cleanup_ctx.append(background('warm_up', handlers.warm_up))
        self.app.cleanup_ctx.append(background('cdsp_monitor', handlers.cdsp_monitor))
        # the room files in the background: the server starts right away, also without network
        self.app.cleanup_ctx.append(background('room_files', handlers.update_room_files))
        # which sources this installation supports, then the stored source takes the DAC
        self.app.cleanup_ctx.append(background('sources', handlers.start_sources))
        self.app.on_shutdown.append(store_on_shutdown)
        return self.app

def main():
    logger.info('headbox %s', VERSION)
    # handles SIGINT and SIGTERM: the pending state is stored, the open requests are cancelled after
    # SHUTDOWN_TIMEOUT_S, then the background tasks
    web.run_app(Application().init_app(), host='0.0.0.0', port=PORT, shutdown_timeout=SHUTDOWN_TIMEOUT_S)

if __name__ == '__main__':
    main()
