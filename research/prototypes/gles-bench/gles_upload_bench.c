/*
 * gles_upload_bench.c — measure RGB24/RGBA texture upload + draw on the device GPU.
 *
 * Creates an EGL pbuffer, uploads frames with glTexSubImage2D and draws a
 * textured quad. Reports upload-only and upload+draw milliseconds per frame.
 *
 * Build:
 *   aarch64-linux-android33-clang -O2 -o gles_upload_bench gles_upload_bench.c \
 *       -lEGL -lGLESv2
 * Usage:
 *   gles_upload_bench WIDTH HEIGHT FRAMES [rgb|rgba]
 */
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

static GLuint compile(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char log[512]; glGetShaderInfoLog(s, sizeof log, NULL, log); fprintf(stderr, "shader: %s\n", log); exit(2); }
    return s;
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: %s W H FRAMES [rgb|rgba]\n", argv[0]); return 2; }
    int w = atoi(argv[1]), h = atoi(argv[2]), frames = atoi(argv[3]);
    int rgba = argc > 4 && !strcmp(argv[4], "rgba");
    int bpp = rgba ? 4 : 3;
    size_t bytes = (size_t)w * h * bpp;
    uint8_t *pixels = malloc(bytes);
    for (size_t i = 0; i < bytes; i++) pixels[i] = (uint8_t)(i * 13 + 7);

    EGLDisplay dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (dpy == EGL_NO_DISPLAY) { fprintf(stderr, "no EGL display\n"); return 2; }
    EGLint major, minor;
    if (!eglInitialize(dpy, &major, &minor)) { fprintf(stderr, "eglInitialize failed\n"); return 2; }

    const EGLint cfgAttr[] = {
        EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
        EGL_NONE
    };
    EGLConfig cfg; EGLint n = 0;
    if (!eglChooseConfig(dpy, cfgAttr, &cfg, 1, &n) || n < 1) { fprintf(stderr, "no config\n"); return 2; }
    const EGLint pbAttr[] = { EGL_WIDTH, w, EGL_HEIGHT, h, EGL_NONE };
    EGLSurface surf = eglCreatePbufferSurface(dpy, cfg, pbAttr);
    if (surf == EGL_NO_SURFACE) { fprintf(stderr, "no pbuffer\n"); return 2; }
    const EGLint ctxAttr[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    EGLContext ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, ctxAttr);
    if (ctx == EGL_NO_CONTEXT) { fprintf(stderr, "no context\n"); return 2; }
    if (!eglMakeCurrent(dpy, surf, surf, ctx)) { fprintf(stderr, "makeCurrent failed\n"); return 2; }

    GLuint tex;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, rgba ? GL_RGBA : GL_RGB, w, h, 0,
                 rgba ? GL_RGBA : GL_RGB, GL_UNSIGNED_BYTE, NULL);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);

    const char *vs =
        "attribute vec2 p; attribute vec2 t; varying vec2 v;"
        "void main(){ v=t; gl_Position=vec4(p,0.0,1.0); }";
    const char *fs =
        "precision mediump float; varying vec2 v; uniform sampler2D s;"
        "void main(){ gl_FragColor=texture2D(s,v); }";
    GLuint prog = glCreateProgram();
    glAttachShader(prog, compile(GL_VERTEX_SHADER, vs));
    glAttachShader(prog, compile(GL_FRAGMENT_SHADER, fs));
    glLinkProgram(prog);
    glUseProgram(prog);
    GLint pos = glGetAttribLocation(prog, "p");
    GLint uv = glGetAttribLocation(prog, "t");
    const GLfloat quad[] = { -1,-1, 1,-1, -1,1, 1,1 };
    const GLfloat texc[] = { 0,1, 1,1, 0,0, 1,0 };
    glVertexAttribPointer(pos, 2, GL_FLOAT, GL_FALSE, 0, quad);
    glEnableVertexAttribArray(pos);
    glVertexAttribPointer(uv, 2, GL_FLOAT, GL_FALSE, 0, texc);
    glEnableVertexAttribArray(uv);
    glViewport(0, 0, w, h);

    double upload_total = 0, draw_total = 0;
    for (int f = 0; f < frames; f++) {
        double t0 = now_ms();
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h,
                        rgba ? GL_RGBA : GL_RGB, GL_UNSIGNED_BYTE, pixels);
        glFinish();
        double t1 = now_ms();
        glClear(GL_COLOR_BUFFER_BIT);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        glFinish();
        double t2 = now_ms();
        upload_total += t1 - t0;
        draw_total += t2 - t1;
        eglSwapBuffers(dpy, surf);
    }
    double secs = (upload_total + draw_total) / 1000.0;
    printf("{\"mode\":\"%s\",\"w\":%d,\"h\":%d,\"frames\":%d,"
           "\"upload_ms\":%.3f,\"draw_ms\":%.3f,\"total_ms\":%.3f,"
           "\"fps\":%.2f,\"gl\":\"%s\"}\n",
           rgba ? "rgba" : "rgb", w, h, frames,
           upload_total / frames, draw_total / frames,
           (upload_total + draw_total) / frames,
           secs > 0 ? frames / secs : 0,
           (const char *)glGetString(GL_RENDERER));
    eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(dpy, ctx);
    eglDestroySurface(dpy, surf);
    eglTerminate(dpy);
    return 0;
}
