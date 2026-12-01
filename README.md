# SkinForge - Next generation Enigma2 skin design

SkinForge is a skin design kit for enigma2 system and plugin skins using:
- **ZAML**, a high level language a skin is written in, with shared building blocks that live in one place and are reused by all plugins;
- **an offline compiler**, `zmlcompile`, that compiles a skin into the plain, flat XML enigma2 loads.

## Quick start

Clone the repo and add its directory to the `PATH`:

```
git clone git@github.com:OpenCockpit/SkinForge.git
```

Compile a plugin's skin, where `<domain>` is the plugin's directory name:

```
zmlcompile <domain> [srcbase] [dstbase] [cmnbase]
```

## Documentation

The [wiki](https://github.com/OpenCockpit/SkinForge/wiki):

| Page | Content |
|---|---|
| [Getting started](https://github.com/OpenCockpit/SkinForge/wiki/Getting-Started) | installation, the directories, compiling a skin or a single screen |
| [Skin examples](https://github.com/OpenCockpit/SkinForge/wiki/Skin-Example) | loops, tables and lists from the Cockpit skins, and a whole screen |
| [Skin design guide](https://github.com/OpenCockpit/SkinForge/wiki/Skin-Design-Guide) | how to structure a screen, and how to check and change a layout |
| [Authoring in ZAML](https://github.com/OpenCockpit/SkinForge/wiki/Authoring-in-ZAML) | the language |
| [The ZAML compiler](https://github.com/OpenCockpit/SkinForge/wiki/ZAML-Compiler) | how the compiler works through a skin, and what it checks |

## Wiki
- https://github.com/xcentaurix/SkinForge/wiki
