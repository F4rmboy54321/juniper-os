/* Shown while Juniper is being installed */
import QtQuick 2.0;
import calamares.slideshow 1.0;

Presentation {
    id: presentation
    function nextSlide() { presentation.goToNextSlide(); }
    Timer { interval: 6000; running: presentation.activatedInCalamares; repeat: true; onTriggered: nextSlide() }

    Slide {
        Rectangle { anchors.fill: parent; color: "#f3f3f3" }
        Image { id: l1; source: "logo.png"; width: 120; height: 120; fillMode: Image.PreserveAspectFit
                anchors.centerIn: parent; anchors.verticalCenterOffset: -50 }
        Text { anchors.top: l1.bottom; anchors.topMargin: 20; anchors.horizontalCenter: parent.horizontalCenter
               text: "Installing Juniper OS…"; font.pixelSize: 26; color: "#1a1a1a" }
        Text { anchors.bottom: parent.bottom; anchors.bottomMargin: 30; anchors.horizontalCenter: parent.horizontalCenter
               text: "This takes about 10 minutes. You can keep using this computer meanwhile."; font.pixelSize: 14; color: "#5c5c5c" }
    }
    Slide {
        Rectangle { anchors.fill: parent; color: "#f3f3f3" }
        Text { anchors.centerIn: parent; horizontalAlignment: Text.AlignHCenter; color: "#1a1a1a"; font.pixelSize: 20
               text: "After the restart, Juniper will ask for your name\nand a password for your account." }
    }
    Slide {
        Rectangle { anchors.fill: parent; color: "#f3f3f3" }
        Text { anchors.centerIn: parent; horizontalAlignment: Text.AlignHCenter; color: "#1a1a1a"; font.pixelSize: 20
               text: "Make it yours: Settings → Personalization lets you pick\nlight or dark mode, an accent color and your wallpaper." }
    }
}
