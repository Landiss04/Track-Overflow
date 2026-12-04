import QtQuick
import QtQuick.Layouts

import "components"
import "../../ui" as Shared

// Hold one switch by hand, or give it back to the PLC program. Opened from
// the Switches panel, only while the CTC Office has the line in maintenance.
// The CTC Office's own command for a switch still wins, and a train still
// locks it: both are the vital block's.
ModalDialog {
    id: root

    property var switches: []
    property int current: 0
    property bool reverse: false
    readonly property var chosen: switches.length > 0
        ? switches[Math.min(current, switches.length - 1)] : null

    // position is "normal", "reverse", or "" to release.
    signal switchSet(string switchId, string position)

    title: qsTr("Set a switch by hand")
    dialogWidth: 440
    onVisibleChanged: {
        // Never propose a stale position.
        if (visible)
            reverse = chosen !== null && chosen.reverse;
    }

    footer: [
        Shared.AppButton {
            text: qsTr("Release")
            variant: "secondary"
            enabled: root.chosen !== null && root.chosen.byHand
            onClicked: {
                root.switchSet(root.chosen.id, "");
                root.close();
            }
        },
        Shared.AppButton {
            text: qsTr("Cancel")
            variant: "secondary"
            onClicked: root.close()
        },
        Shared.AppButton {
            objectName: "applyHandSwitch"
            text: qsTr("Apply")
            variant: "primary"
            enabled: root.chosen !== null
            onClicked: {
                root.switchSet(root.chosen.id, root.reverse ? "reverse" : "normal");
                root.close();
            }
        }
    ]

    Shared.SelectField {
        Layout.fillWidth: true
        label: qsTr("Switch")
        model: root.switches.map(function (each) { return each.name; })
        currentIndex: root.current
        onCommitted: function (value) {
            root.current = root.switches.findIndex(
                function (each) { return each.name === value; });
            root.reverse = root.chosen.reverse;
        }
    }

    Shared.SegmentedToggle {
        Layout.fillWidth: true
        options: [qsTr("Normal"), qsTr("Reverse")]
        currentIndex: root.reverse ? 1 : 0
        onActivated: function (index) { root.reverse = index === 1; }
    }

    Shared.HelperText {
        Layout.fillWidth: true
        text: root.chosen === null ? ""
            : qsTr("Normal routes to %1. Reverse routes to %2. The switch stays "
                + "where you put it until you release it or the CTC Office ends "
                + "maintenance. The CTC Office's own command for it still wins, "
                + "and it does not move under a train.")
                .arg(root.chosen.normalTo).arg(root.chosen.reverseTo)
    }
}
