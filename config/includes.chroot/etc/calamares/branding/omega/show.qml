import QtQuick 2.0;
import calamares.slideshow 1.0;

Presentation
{
    id: presentation

    Timer {
        interval: 20000
        repeat: true
        onTriggered: presentation.goToNextSlide()
    }

    Slide {
        Image {
            id: omegaBackground
            source: "omega-wallpaper.jpeg"
            width: 467; height: 263
            fillMode: Image.PreserveAspectFit
            anchors.centerIn: parent
        }
        Text {
            anchors.horizontalCenter: omegaBackground.horizontalCenter
            anchors.top: omegaBackground.bottom
            text: qsTr("Bem-vindo ao Ômega OS.<br/>" +
                  "O restante da instalação é automático e deve terminar em poucos minutos.")
            wrapMode: Text.WordWrap
            width: 600
            horizontalAlignment: Text.Center
        }
    }
}
