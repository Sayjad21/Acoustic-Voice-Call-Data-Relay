#include "AcousticRelayMediaHandler.h"

class AcousticRelayMediaHandler : public jami::CallMediaHandler {
public:
    AcousticRelayMediaHandler() = default;

    // StreamData is declared at global scope in streamdata.h, not inside
    // namespace jami — jami::StreamData doesn't exist (this failed to compile
    // before: "not a type").
    void notifyAVFrameSubject(const StreamData& data,
                               jami::avSubjectPtr subject) override {
        // StreamData::direction is a bool (isReceived): false = local/outgoing,
        // true = received/incoming — not a string, despite how this read before.
        if (!data.direction) {
            // Outgoing audio — this is where we inject FSK
            outgoing_subject_ = subject;
            subject->attach(&send_observer_);
        } else {
            // Incoming audio — this is where we demodulate FSK
            incoming_subject_ = subject;
            subject->attach(&recv_observer_);
        }
    }

    std::map<std::string, std::string> getCallMediaHandlerDetails() override {
        return {
            {"name",     "AcousticRelay"},
            {"iconPath", ""},
            {"pluginId", "AcousticRelay"},
            {"attached", attached_ ? "1" : "0"},
            {"dataType", "0"} // 0 = audio
        };
    }

    void detach() override {
        if (auto s = outgoing_subject_.lock()) s->detach(&send_observer_);
        if (auto s = incoming_subject_.lock()) s->detach(&recv_observer_);
        attached_ = false;
    }

    bool preferenceMapHasKey(const std::string& key) override {
        return key == "message" || key == "mode";
    }

    void setPreferenceAttribute(const std::string& key,
                                 const std::string& value) override {
        if (key == "mode" && value == "send") {
            // Read message from preferences and start sending
            send_observer_.startSending(pending_message_);
        } else if (key == "mode" && value == "receive") {
            recv_observer_.startReceiving();
        } else if (key == "mode" && value == "stop_receive") {
            last_decoded_ = recv_observer_.stopReceiving();
            // No D-Bus getter exposes plugin-internal state, so there was previously
            // no way to observe the decoded result short of reading process memory.
            // Print to stderr (daemon log) as the only currently-wired-up channel —
            // sendWebViewMessage would need a webview attached, which this handler
            // (dataType=0/audio, no UI) doesn't have.
            if (last_decoded_.empty())
                std::fprintf(stderr, "AcousticRelay: decode FAILED — empty/no valid frame recovered\n");
            else
                std::fprintf(stderr, "AcousticRelay: decoded message: \"%s\"\n", last_decoded_.c_str());
        } else if (key == "message") {
            pending_message_ = value;
        }
    }

private:
    bool attached_ = true;
    std::string pending_message_;
    std::string last_decoded_;

    AcousticRelayObserver send_observer_;
    AcousticRelayObserver recv_observer_;

    std::weak_ptr<jami::Observable<AVFrame*>> outgoing_subject_;
    std::weak_ptr<jami::Observable<AVFrame*>> incoming_subject_;
};

// Factory functions called from main.cpp's JAMI_dynPluginInit — kept here so
// main.cpp never needs the full AcousticRelayMediaHandler class definition.
extern "C" {
    jami::CallMediaHandler* createMediaHandler() {
        return new AcousticRelayMediaHandler();
    }

    void destroyMediaHandler(jami::CallMediaHandler* handler) {
        delete handler;
    }
}
