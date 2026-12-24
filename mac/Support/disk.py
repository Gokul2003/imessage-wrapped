"""The window of the disk image people download. ../disk.sh gives this to dmgbuild, which looks for exactly these names."""
import os

app = defines["app"]                            # noqa: F821, dmgbuild puts it here
name = os.path.basename(app)

files = [app]                                   # no hide_extensions: that writes on the app, and its signature is no longer valid
background = defines["picture"]                 # noqa: F821, from disk.swift: larger than the window, in case somebody widens it
icon_locations = {name: (112, 196)}             # the middle of the icon, left of the bubble in the picture
icon_size, text_size = 144, 14
window_rect = ((400, 280), (740, 432))          # from the bottom left of the screen. 32 of the height are the title bar
default_view, arrange_by, label_pos = "icon-view", None, "bottom"
include_icon_view_settings = True
show_status_bar = show_tab_view = show_toolbar = show_pathbar = show_sidebar = False

filesystem, format = "HFS+", "UDZO"             # Chrome looks into these two before it calls a new file suspicious, not into others
