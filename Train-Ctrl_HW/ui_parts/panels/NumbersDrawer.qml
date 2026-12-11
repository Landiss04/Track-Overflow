// Every number behind the four readouts, one press away. Closed by
// default: the driving view shows what is needed to drive, and this is
// what is needed to debug.
//
// To be removed in the final iteration, with everything that serves
// only this drawer (each marked so): OPEN_ISSUES.md, Notes.
import QtQuick
import QtQuick.Layouts
import "../../../ui"

ColumnLayout {
    id: root

    property bool expanded: false
    readonly property var s: controller.snapshot

    // Display units only (truth conventions/units.md): the backend converted
    // these on the way out, so nothing here does arithmetic beyond
    // rounding.
    function mph(value) { return Math.round(value) + " mph"; }
    function kilowatts(value) { return Number(value).toFixed(1) + " kW"; }

    spacing: 0

    AppButton {
        id: disclosure
        Layout.fillWidth: true
        variant: "ghost"
        size: "small"
        implicitHeight: theme.control_h_md
        text: root.expanded ? qsTr("Hide all numbers")
                            : qsTr("Show all numbers")
        onClicked: root.expanded = !root.expanded

        background: Rectangle {
            color: disclosure.hovered ? theme.accent_subtle : theme.bg_raised

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                implicitHeight: 1
                color: theme.border
            }

            Rectangle {
                anchors.fill: parent
                anchors.margins: -4
                visible: disclosure.visualFocus
                color: "transparent"
                border.width: 2
                border.color: theme.focus_ring
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: theme.space_2
        Layout.leftMargin: theme.space_4
        Layout.rightMargin: theme.space_4
        Layout.bottomMargin: 0
        spacing: theme.space_4
        visible: root.expanded


        // The three cards share one height whatever their rows. Each
        // card's rows sit at the top of an Item that takes the spare
        // height: a layout would not stretch past its rows, and would
        // push the extra into the card's header instead. Rows sit
        // theme.space_2 apart, KeyValueRow's own gap above its rule, so
        // each rule is midway between two rows.

        Card {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.fillHeight: true
            title: qsTr("Motion")
            fillBody: true

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: motionRows.implicitHeight

                ColumnLayout {
                    id: motionRows
                    anchors.left: parent.left
                    anchors.right: parent.right
                    spacing: theme.space_2

                    KeyValueRow {
                        Layout.fillWidth: true
                        label: qsTr("Current speed")
                        value: root.mph(root.s.actual_mph)
                    }
                    KeyValueRow {
                        Layout.fillWidth: true
                        label: qsTr("Target speed")
                        value: root.mph(root.s.target_mph)
                    }
                    KeyValueRow {
                        Layout.fillWidth: true
                        rule: false
                        label: qsTr("Commanded speed")
                        // No Track Signal to show with signal pickup
                        // failed.
                        value: root.s.fault_pickup
                            ? "--" : root.mph(root.s.commanded_mph)
                    }
                }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.fillHeight: true
            title: qsTr("Engine")
            fillBody: true

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: engineRows.implicitHeight

                ColumnLayout {
                    id: engineRows
                    anchors.left: parent.left
                    anchors.right: parent.right
                    spacing: theme.space_2

                    KeyValueRow {
                        Layout.fillWidth: true
                        label: qsTr("Power command")
                        value: root.kilowatts(root.s.power_kw)
                    }
                    KeyValueRow {
                        Layout.fillWidth: true
                        label: qsTr("Max engine power")
                        value: root.kilowatts(root.s.max_power_kw)
                    }
                    KeyValueRow {
                        Layout.fillWidth: true
                        rule: false
                        label: qsTr("Gains, Kp / Ki")
                        value: Math.round(root.s.kp) + " / "
                            + Math.round(root.s.ki)
                    }
                }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.fillHeight: true
            title: qsTr("Brakes")
            fillBody: true

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                implicitHeight: brakeRows.implicitHeight

                ColumnLayout {
                    id: brakeRows
                    anchors.left: parent.left
                    anchors.right: parent.right
                    spacing: theme.space_2

                    KeyValueRow {
                        Layout.fillWidth: true
                        label: qsTr("Service brake")
                        value: root.s.service_brake ? qsTr("Engaged")
                                                    : qsTr("Released")
                    }
                    KeyValueRow {
                        Layout.fillWidth: true
                        rule: false
                        label: qsTr("Emergency brake")
                        value: root.s.emergency_brake ? qsTr("Engaged")
                                                      : qsTr("Released")
                    }
                }
            }
        }
    }
}