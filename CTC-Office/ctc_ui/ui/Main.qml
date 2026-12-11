// CTC Office application window. The panels read and act on the live
// CTC module through `ctc` (ctc_ui/ctc_host.py). Window-level UI state
// (mode, occupancy window, selected train) lives here.
//
// Sizing and scaling come from the shared ui/ScaledWindow.qml; __main__.py
// installs the matching aspect lock. Do not resize the window from here.
import QtQuick
import QtQuick.Layouts
import "components"
import "panels"
import "views"
import "../../../ui"

ScaledWindow {
    id: window

    // 0 = Automatic, 1 = Manual, 2 = Maintenance.
    property int modeIndex: 0
    // closed | open | docked
    property string occupancyState: "closed"
    property string selectedTrainId: ""
    // The TrackMapModel from __main__.py's `trackMap` context property,
    // named apart from TrackViewPanel.trackMap so the binding cannot
    // resolve to the panel's own property.
    readonly property var trackMapModel: trackMap
    // Modal scrim: --text-primary at 40 % alpha. The shared theme has no
    // scrim token, so it is derived here rather than hard-coded.
    readonly property color scrimBase: theme.text_primary
    readonly property color scrimColor: Qt.rgba(
        scrimBase.r, scrimBase.g, scrimBase.b, 0.4)
    readonly property bool modalOpen: occupancyState === "open"

    title: qsTr("CTC Office")

    // The window opens in Automatic mode: the CTC runs a loaded
    // schedule from the start.
    Component.onCompleted: ctc.setAutomaticMode(modeIndex === 0)

    // A selected train that is no longer known (not followed, no order)
    // clears the selection.
    Connections {
        target: ctc
        function onStateChanged() {
            if (window.selectedTrainId !== ""
                    && !ctc.trains.some(function (train) {
                        return train.train === window.selectedTrainId;
                    }))
                window.selectedTrainId = "";
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        CtcHeader {
            id: header
            Layout.fillWidth: true
            moduleName: qsTr("CTC Office — Dispatcher Console")
            // Fixed: the CTC has a single, named operator.
            operatorName: "Stephen Philips"
            modes: [qsTr("Automatic"), qsTr("Manual"),
                qsTr("Maintenance")]
            modeIndex: window.modeIndex
            occupancyOpen: window.occupancyState !== "closed"
            onModeActivated: function (index) {
                window.modeIndex = index;
                // Automatic mode runs the loaded schedule; maintenance
                // mode lets the dispatcher close blocks and set switches.
                ctc.setAutomaticMode(index === 0);
                ctc.setMaintenanceMode(index === 2);
            }
            onOccupancyClicked: window.occupancyState = "open"
            // simClock is the shared simulation clock from __main__.py.
            clock: simClock.timeText
            paused: simClock.paused
            speed: simClock.speed
            onPauseRequested: simClock.pause()
            onResumeRequested: simClock.resume()
            onSpeedRequested: function (speed) { simClock.setSpeed(speed); }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: theme.space_3
            spacing: theme.space_3

            TrackViewPanel {
                id: trackView
                trackMap: window.trackMapModel
                blockStates: ctc.blockStates
                crossingStates: ctc.crossingStates
                signalStates: ctc.signalStates
                mapTrains: ctc.mapTrains
                selectedTrainId: window.selectedTrainId
                routeStates: {
                    ctc.revision;
                    return ctc.routeStates(window.selectedTrainId);
                }
                Layout.fillWidth: true
                Layout.fillHeight: true
                occupancyDocked: window.occupancyState === "docked"
                occupancySummary: ctc.trains.length === 1 ? qsTr("1 train")
                    : qsTr("%1 trains").arg(ctc.trains.length)
                onLineFilterActivated: function (index) {
                    lineFilterIndex = index;
                }
                onOccupancyExpandRequested: window.occupancyState = "open"
                onOccupancyCloseRequested: window.occupancyState = "closed"
            }

            StackLayout {
                // Pinned: wrapped text reports its unwrapped width as
                // implicit width and would otherwise crowd out the
                // track view.
                Layout.preferredWidth: 760
                Layout.minimumWidth: 760
                Layout.maximumWidth: 760
                Layout.fillHeight: true
                currentIndex: window.modeIndex

                AutomaticView {
                    host: ctc
                    selectedTrainId: window.selectedTrainId
                    scheduleFile: ctc.scheduleFile
                    scheduleStart: ctc.scheduleStart
                    scheduleError: ctc.scheduleError
                    departures: ctc.departures
                    dispatchRunning: ctc.dispatchRunning
                    dispatchPaused: ctc.dispatchPaused
                    onClearSelectionRequested: window.selectedTrainId = ""
                    onScheduleFileSelected: function (fileUrl) {
                        ctc.loadSchedule(fileUrl);
                    }
                    onDispatchPauseRequested: function (paused) {
                        ctc.setDispatchPaused(paused);
                    }
                }

                ManualView {
                    host: ctc
                    selectedTrainId: window.selectedTrainId
                    onClearSelectionRequested: window.selectedTrainId = ""
                }

                MaintenanceView { host: ctc }
            }
        }
    }

    // Notices: a Track Controller update staged while the clock is
    // paused, and orders the CTC cancelled itself (block closed or
    // failed). Laid over the panels just under the header, not in the
    // column, so a notice appearing never moves a control from under
    // the dispatcher's pointer (SCRUM-220).
    Rectangle {
        objectName: "notice-banner"
        x: theme.space_3
        y: header.height + theme.space_3
        width: parent.width - 2 * theme.space_3
        height: noticeRow.implicitHeight
        z: 5
        visible: ctc.notices.length > 0
        color: theme.bg_surface
        radius: theme.radius_md

        RowLayout {
            id: noticeRow
            anchors.fill: parent
            spacing: theme.space_3

            Callout {
                Layout.fillWidth: true
                variant: "warning"
                heading: qsTr("Notice")
                body: ctc.notices.join("\n")
            }

            AppButton {
                Layout.alignment: Qt.AlignVCenter
                Layout.rightMargin: theme.space_2
                variant: "secondary"
                size: "small"
                text: qsTr("Dismiss")
                onClicked: ctc.dismissNotices()
            }
        }
    }

    // Modal scrim: swallows clicks behind the open occupancy window.
    // The header sits under it, so it cannot be reopened while open.
    Rectangle {
        anchors.fill: parent
        color: window.scrimColor
        visible: window.modalOpen

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onClicked: window.occupancyState = "closed"
            onWheel: function (wheel) { wheel.accepted = true; }
        }
    }

    OccupancyWindow {
        width: 912
        height: 516
        anchors.centerIn: parent
        trains: ctc.trains
        visible: window.occupancyState === "open"
        onMinimizeRequested: window.occupancyState = "docked"
        onCloseRequested: window.occupancyState = "closed"
        onTrainSelected: function (trainId) {
            window.selectedTrainId = trainId;
            window.occupancyState = "docked";
        }
    }

    // Reversal alerts: on top of everything, with their own scrim. The
    // scrim swallows clicks but does not dismiss: the dispatcher picks.
    Rectangle {
        anchors.fill: parent
        color: window.scrimColor
        visible: reversalAlert.visible

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: function (wheel) { wheel.accepted = true; }
        }
    }

    ReversalAlert {
        id: reversalAlert
        anchors.centerIn: parent
        alerts: ctc.reversalAlerts
        onDismissRequested: function (trainId) {
            ctc.dismissReversal(trainId);
        }
        onSelectRequested: function (trainId) {
            ctc.dismissReversal(trainId);
            window.selectedTrainId = trainId;
            if (window.occupancyState === "open")
                window.occupancyState = "docked";
        }
    }
}
