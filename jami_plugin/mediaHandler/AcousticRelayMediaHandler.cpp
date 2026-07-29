#include "AcousticRelayMediaHandler.h"

class AcousticRelayMediaHandler : public jami::CallMediaHandler {
public:
    AcousticRelayMediaHandler() = default;

    void notifyAVFrameSubject(const jami::StreamData& data,
                               jami::avSubjectPtr subject) override {
        if (data.direction == "out") {
            // Outgoing audio — this is where we inject FSK
            outgoing_subject_ = subject;
            subject->attach(&send_observer_);
        } else if (data.direction == "in") {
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
            // Emit result through Jami's preference/notification system if applicable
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

// Plugin registration (required by Jami plugin system)
extern "C" {
    jami::CallMediaHandler* createMediaHandler() {
        return new AcousticRelayMediaHandler();
    }
}
