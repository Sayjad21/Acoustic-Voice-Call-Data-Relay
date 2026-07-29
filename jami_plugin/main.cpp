// Plugin entry point. The daemon dlopen()s the built .so and dlsym()s for
// "JAMI_dynPluginInit" (see JAMI_DYN_INIT_FUNC_NAME in plugin/jamiplugin.h) —
// JAMI_PLUGIN_INIT_DYNAMIC(api) below expands to exactly that extern "C" function.
//
// Verified against the real daemon source (src/plugin/{jamiplugin.h,pluginmanager.cpp,
// callservicesmanager.cpp}): CallServicesManager registers a "CallMediaHandlerManager"
// component manager unconditionally at daemon startup. A plugin does NOT need
// JAMI_PluginAPI.registerObjectFactory/createObject for a CallMediaHandler — that
// factory/createObject path exists in pluginmanager.cpp but has no caller for this
// handler type. The only thing that was actually missing (per progress.md/todo_v3's
// "settings appear but daemon never instantiates the handler" symptom) is this file:
// nothing ever called api->manageComponent(), so CallServicesManager's registration
// lambda was never invoked and the handler never entered its callMediaHandlers_ list.
#include "plugin/jamiplugin.h"
#include "plugin/mediahandler.h"

extern "C" {
    jami::CallMediaHandler* createMediaHandler();
    void destroyMediaHandler(jami::CallMediaHandler* handler);
}

// JAMI_PLUGIN_INIT_DYNAMIC(pname) macro-expands to
// "(extern "C" JAMI_PluginExitFunc JAMI_dynPluginInit(const JAMI_PluginAPI*(pname)))" —
// note the outer parens wrap the *entire* linkage-specification, which is not
// valid C++ grammar for a function definition (verified: g++ rejects it,
// "expected unqualified-id before 'extern'"). Writing the entry point by hand
// instead — still exactly JAMI_DYN_INIT_FUNC_NAME ("JAMI_dynPluginInit") with
// JAMI_PluginInitFunc's signature, which is all dlsym()/PluginManager care about.
extern "C" JAMI_PluginExitFunc
JAMI_dynPluginInit(const JAMI_PluginAPI* api)
{
    if (!api)
        return nullptr;

    jami::CallMediaHandler* handler = createMediaHandler();
    // Must contain a path separator or PluginPreferencesUtils' rootPath split in
    // CallServicesManager::registerComponentsLifeCycleManagers degrades to using
    // the whole id — harmless, but this matches the convention it expects.
    handler->setId("AcousticRelay/AcousticRelayMediaHandler");

    int32_t result = api->manageComponent(api,
                                           "CallMediaHandlerManager",
                                           static_cast<void*>(handler));
    if (result < 0) {
        destroyMediaHandler(handler);
        return nullptr;
    }

    // manageComponent() success means CallServicesManager's registerMediaHandler
    // lambda moved `handler` into its own CallMediaHandlerPtr (owning smart pointer) —
    // ownership has transferred to the daemon. It gets destroyed via the paired
    // unregisterMediaHandler lambda (called from PluginManager::destroyPluginComponents
    // during unload, before this exit function runs), so there is nothing left for
    // this plugin to free here. Deleting it again would double-free.
    return [] {};
}
