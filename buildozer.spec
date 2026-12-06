[app]
title = Hunter Arena
package.name = hunterarena
package.domain = org.hunter
source.dir = .
source.include_exts = py,png,jpg,json
source.exclude_dirs = .github,bin,.buildozer,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0
orientation = landscape
fullscreen = 1
android.permissions =
android.api = 33
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
