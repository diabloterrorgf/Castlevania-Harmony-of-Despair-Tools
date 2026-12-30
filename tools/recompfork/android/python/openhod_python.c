// Python inside OpenHoD's Android app: one function for LoaderService.java, which runs tools/modloader/phone.py with it.
// All calls come from one thread, which keeps Python's lock: nothing else in that process uses Python.
#include <Python.h>
#include <jni.h>
#include <stdlib.h>

// The Python exception as text (cleared), for an answer the service can show.
static jstring Failed(JNIEnv* env, const char* where) {
  PyErr_Print();  // (to logcat)
  char text[160];
  snprintf(text, sizeof(text), "{\"ok\": false, \"text\": \"the Mod Loader could not run (%s)\"}", where);
  return (*env)->NewStringUTF(env, text);
}

static int Start(const char* home) {
  PyConfig config;
  PyConfig_InitIsolatedConfig(&config);  // (no environment variables, no user folders)
  config.write_bytecode = 1;             // (compiled once, beside the files: later calls are quicker)
  PyStatus status = PyConfig_SetBytesString(&config, &config.home, home);
  if (!PyStatus_Exception(status)) status = Py_InitializeFromConfig(&config);
  PyConfig_Clear(&config);
  return !PyStatus_Exception(status);
}

// phone.run(folder, command, argument) with phone.py from tools; the answer is ASCII JSON.
JNIEXPORT jstring JNICALL Java_dev_openhod_app_LoaderService_python(JNIEnv* env, jclass self, jstring home, jstring tools,
                                                                    jstring folder, jstring command, jstring argument) {
  (void)self;
  jstring given[5] = {home, tools, folder, command, argument};
  const char* text[5];
  for (int i = 0; i < 5; ++i) text[i] = (*env)->GetStringUTFChars(env, given[i], NULL);
  jstring out = NULL;
  if (!Py_IsInitialized() && !Start(text[0])) {
    out = (*env)->NewStringUTF(env, "{\"ok\": false, \"text\": \"the Mod Loader could not start\"}");
  } else {
    PyObject* path = PySys_GetObject("path");  // (borrowed)
    PyObject* entry = PyUnicode_DecodeFSDefault(text[1]);
    int known = path && entry ? PySequence_Contains(path, entry) : -1;
    if (known == 0) known = PyList_Insert(path, 0, entry);
    Py_XDECREF(entry);
    PyObject* phone = known < 0 ? NULL : PyImport_ImportModule("phone");
    PyObject* answer = phone ? PyObject_CallMethod(phone, "run", "sss", text[2], text[3], text[4]) : NULL;
    const char* json = answer ? PyUnicode_AsUTF8(answer) : NULL;
    out = json ? (*env)->NewStringUTF(env, json) : Failed(env, phone ? "its answer is missing" : "its files are damaged");
    Py_XDECREF(answer);
    Py_XDECREF(phone);
  }
  for (int i = 0; i < 5; ++i) (*env)->ReleaseStringUTFChars(env, given[i], text[i]);
  return out;
}
