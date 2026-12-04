from bot.handlers.admin import broadcast, channels, files, panel, support, users

# panel first (owns /panel, /cancel); support before files (replies would otherwise be saved as uploads);
# files last of the admin routers (catches every upload)
routers = [panel.router, broadcast.router, channels.router, users.router, support.router, files.router]
