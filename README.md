# Termux sobre apkc

Port y capa de preparación para compilar la aplicación Android de Termux con [apkc](https://github.com/Leonisaurov/apkc), el sistema de construcción nativo Java para Android.

> **Estado: trabajo inicial.** Este repositorio acaba de crearse y todavía no produce un APK de Termux. La aplicación completa no encaja directamente en la estructura básica de apkc; el trabajo debe resolver explícitamente sus dependencias Android, recursos, bibliotecas y bootstrap nativo antes de poder afirmar que compila.

## Alcance

Este proyecto apunta a la aplicación principal **Termux** (interfaz y emulador de terminal). No incluye los repositorios de paquetes Linux ni las aplicaciones complementarias Termux:API, Boot, Styling, Widget, Tasker o Float.

- Código fuente original: [termux/termux-app](https://github.com/termux/termux-app)
- Constructor objetivo: [Leonisaurov/apkc](https://github.com/Leonisaurov/apkc)
- Licencia del proyecto de origen: GPL-3.0-only; se conservarán los avisos y licencias de las bibliotecas con excepciones.

## Por qué requiere una adaptación

apkc compila un proyecto Android sencillo desde `AndroidManifest.xml`, `src/`, `res/`, `jar/`, `lib/` y `assets/`. El proyecto actual de Termux usa una construcción Gradle de varios módulos, dependencias Android en formato AAR, recursos y clases generadas por Gradle, sustituciones en el manifiesto y código nativo NDK para la integración del bootstrap. Copiar las carpetas Java no basta para producir una aplicación funcional.

El port tendrá que preparar esos insumos de forma reproducible y conservar las funciones de la aplicación. Hasta completar esa preparación, cualquier APK generado como demo o shell de muestra **no** debe llamarse Termux.

## Estructura objetivo

El importador colocará las entradas que apkc sí entiende en una carpeta de proyecto:

```text
project/
├── AndroidManifest.xml
├── src/
├── res/
├── jar/
├── lib/<abi>/
└── assets/
```

Las dependencias y versiones se fijarán en archivos del importador; no se incorporarán binarios descargados ni claves de firma privadas al repositorio.

## Estado de compilación

Todavía no hay una compilación APKC reproducible. Consulta [PORTING.md](PORTING.md) para el inventario de incompatibilidades y el orden de implementación. No instalar el resultado en lugar de Termux oficial hasta que el port tenga compilación y validación funcional verificables.
