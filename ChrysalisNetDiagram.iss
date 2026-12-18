#define MyAppName "Chrysalis NetDiagram"
#define MyAppVersion "1.0"
#define MyAppPublisher "Chrysalis Network Solutions"
#define MyAppExeName "chrysalis-netdiagram.exe"
#define OllamaInstallerName "OllamaSetup.exe"
#define OllamaModel "qwen2.5-coder:7b"

[Setup]
AppId={{8D6E1B4A-7C9E-4E2A-B3F1-91A4C5E6D701}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=output_installer
OutputBaseFilename=ChrysalisNetDiagram_Setup_v1
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el Escritorio"; GroupDescription: "Accesos directos:"; Flags: checkedonce

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#OllamaInstallerName}"; DestDir: "{tmp}"; Flags: ignoreversion deleteafterinstall

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\{#OllamaInstallerName}"; Parameters: ""; StatusMsg: "Instalando Ollama..."; Flags: postinstall waituntilterminated
Filename: "{localappdata}\Programs\Ollama\ollama.exe"; Parameters: "pull {#OllamaModel}"; StatusMsg: "Descargando modelo {#OllamaModel} en Ollama..."; Flags: postinstall nowait; Check: FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))