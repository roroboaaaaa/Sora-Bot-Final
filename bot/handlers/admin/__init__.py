from bot.handlers.admin import broadcast, channels, files, panel, users

# panel first (owns /panel, /cancel); files last of the admin routers (catches every upload)
routers = [panel.router, broadcast.router, channels.router, users.router, files.router]
