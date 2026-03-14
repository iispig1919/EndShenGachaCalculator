import matplotlib.font_manager
from matplotlib.font_manager import FontProperties

fonts = matplotlib.font_manager.findSystemFonts(fontpaths=None, fontext='ttf')
print("Available fonts:")
for font in fonts:
    try:
        prop = FontProperties(fname=font)
        print(f"- {prop.get_name()} ({font})")
    except:
        pass
