import sys
import serial
import serial.tools.list_ports

from datetime import datetime

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QComboBox, QPlainTextEdit, QLineEdit, QCheckBox,
    QFileDialog, QMessageBox, QHBoxLayout, QVBoxLayout,
    QGroupBox
)


class SerialReader(QThread):
    data_received = Signal(bytes)
    error_occurred = Signal(str)

    def __init__(self, serial_port):
        super().__init__()
        self.serial_port = serial_port
        self.running = True

    def run(self):
        while self.running:
            try:
                data = self.serial_port.read(1024)
                if data:
                    self.data_received.emit(data)
            except Exception as error:
                if self.running:
                    self.error_occurred.emit(str(error))
                break

    def stop(self):
        self.running = False


class UartTerminal(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Uart protocol analyzer")
        self.resize(1050, 650)

        self.serial_port = None
        self.reader_thread = None

        self.init_ui()
        self.refresh_ports()

    def init_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)

        # ---------------- Serial Configuration ----------------

        config_group = QGroupBox("UART Configuration")
        config_layout = QHBoxLayout(config_group)

        self.port_combo = QComboBox()
        self.refresh_button = QPushButton("Refresh")

        self.baud_combo = QComboBox()
        self.baud_combo.addItems([
            "9600", "19200", "38400",
            "57600", "115200", "230400",
            "460800", "921600"
        ])
        self.baud_combo.setCurrentText("115200")

        self.data_bits_combo = QComboBox()
        self.data_bits_combo.addItems(["5", "6", "7", "8"])
        self.data_bits_combo.setCurrentText("8")

        self.parity_combo = QComboBox()
        self.parity_combo.addItems(["None", "Even", "Odd", "Mark", "Space"])

        self.stop_bits_combo = QComboBox()
        self.stop_bits_combo.addItems(["1", "1.5", "2"])

        self.connect_button = QPushButton("Connect")
        self.disconnect_button = QPushButton("Disconnect")
        self.disconnect_button.setEnabled(False)

        config_layout.addWidget(QLabel("COM Port:"))
        config_layout.addWidget(self.port_combo)
        config_layout.addWidget(self.refresh_button)

        config_layout.addWidget(QLabel("Baud:"))
        config_layout.addWidget(self.baud_combo)

        config_layout.addWidget(QLabel("Data:"))
        config_layout.addWidget(self.data_bits_combo)

        config_layout.addWidget(QLabel("Parity:"))
        config_layout.addWidget(self.parity_combo)

        config_layout.addWidget(QLabel("Stop:"))
        config_layout.addWidget(self.stop_bits_combo)

        config_layout.addWidget(self.connect_button)
        config_layout.addWidget(self.disconnect_button)

        main_layout.addWidget(config_group)

        # ---------------- Terminal Display ----------------

        terminal_group = QGroupBox("UART Terminal")
        terminal_layout = QVBoxLayout(terminal_group)

        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        terminal_layout.addWidget(self.terminal)

        # Terminal controls
        controls_layout = QHBoxLayout()

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["ASCII", "HEX"])

        self.timestamp_checkbox = QCheckBox("Show timestamps")
        self.timestamp_checkbox.setChecked(True)

        self.clear_button = QPushButton("Clear")
        self.save_button = QPushButton("Save Log")

        controls_layout.addWidget(QLabel("Display Mode:"))
        controls_layout.addWidget(self.mode_combo)
        controls_layout.addWidget(self.timestamp_checkbox)
        controls_layout.addStretch()
        controls_layout.addWidget(self.clear_button)
        controls_layout.addWidget(self.save_button)

        terminal_layout.addLayout(controls_layout)

        main_layout.addWidget(terminal_group, stretch=1)

        # ---------------- Transmit Section ----------------

        tx_group = QGroupBox("Transmit Data")
        tx_layout = QHBoxLayout(tx_group)

        self.tx_input = QLineEdit()
        self.tx_input.setPlaceholderText("Enter data to transmit...")

        self.newline_combo = QComboBox()
        self.newline_combo.addItems([
            "No ending",
            "CR",
            "LF",
            "CR + LF"
        ])

        self.send_button = QPushButton("Send")
        self.send_button.setEnabled(False)

        tx_layout.addWidget(self.tx_input, stretch=1)
        tx_layout.addWidget(self.newline_combo)
        tx_layout.addWidget(self.send_button)

        main_layout.addWidget(tx_group)

        # ---------------- Status Bar ----------------

        self.statusBar().showMessage("Disconnected")

        # ---------------- Button Connections ----------------

        self.refresh_button.clicked.connect(self.refresh_ports)
        self.connect_button.clicked.connect(self.connect_serial)
        self.disconnect_button.clicked.connect(self.disconnect_serial)

        self.send_button.clicked.connect(self.send_data)
        self.tx_input.returnPressed.connect(self.send_data)

        self.clear_button.clicked.connect(self.terminal.clear)
        self.save_button.clicked.connect(self.save_log)

    # ---------------------------------------------------------
    # COM Port Detection
    # ---------------------------------------------------------

    def refresh_ports(self):

        current_port = self.port_combo.currentData()

        self.port_combo.clear()

        ports = serial.tools.list_ports.comports()

        for port in ports:
            description = f"{port.device} - {port.description}"
            self.port_combo.addItem(description, port.device)

        if current_port:
            index = self.port_combo.findData(current_port)
            if index >= 0:
                self.port_combo.setCurrentIndex(index)

        if self.port_combo.count() == 0:
            self.port_combo.addItem("No COM ports found", None)

    # ---------------------------------------------------------
    # UART Connection
    # ---------------------------------------------------------

    def connect_serial(self):

        port_name = self.port_combo.currentData()

        if not port_name:
            QMessageBox.warning(
                self, "UART Error", "No COM port selected."
            )
            return

        parity_map = {
            "None": serial.PARITY_NONE,
            "Even": serial.PARITY_EVEN,
            "Odd": serial.PARITY_ODD,
            "Mark": serial.PARITY_MARK,
            "Space": serial.PARITY_SPACE
        }

        stop_bits_map = {
            "1": serial.STOPBITS_ONE,
            "1.5": serial.STOPBITS_ONE_POINT_FIVE,
            "2": serial.STOPBITS_TWO
        }

        try:
            self.serial_port = serial.Serial(
                port=port_name,
                baudrate=int(self.baud_combo.currentText()),
                bytesize=int(self.data_bits_combo.currentText()),
                parity=parity_map[self.parity_combo.currentText()],
                stopbits=stop_bits_map[self.stop_bits_combo.currentText()],
                timeout=0.1
            )

            self.reader_thread = SerialReader(self.serial_port)
            self.reader_thread.data_received.connect(self.display_received_data)
            self.reader_thread.error_occurred.connect(self.handle_serial_error)
            self.reader_thread.start()

            self.connect_button.setEnabled(False)
            self.disconnect_button.setEnabled(True)
            self.send_button.setEnabled(True)

            self.port_combo.setEnabled(False)
            self.baud_combo.setEnabled(False)
            self.data_bits_combo.setEnabled(False)
            self.parity_combo.setEnabled(False)
            self.stop_bits_combo.setEnabled(False)
            self.refresh_button.setEnabled(False)

            self.statusBar().showMessage(
                f"Connected: {port_name} | "
                f"{self.baud_combo.currentText()} baud"
            )

            self.append_terminal("[SYSTEM] UART connected")

        except Exception as error:
            self.serial_port = None
            QMessageBox.critical(
                self, "Connection Error", str(error)
            )

    # ---------------------------------------------------------
    # UART Disconnection
    # ---------------------------------------------------------

    def disconnect_serial(self):

        if self.reader_thread is not None:
            self.reader_thread.stop()
            self.reader_thread.wait()
            self.reader_thread = None

        if self.serial_port is not None:
            try:
                if self.serial_port.is_open:
                    self.serial_port.close()
            except Exception:
                pass

            self.serial_port = None

        self.connect_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        self.send_button.setEnabled(False)

        self.port_combo.setEnabled(True)
        self.baud_combo.setEnabled(True)
        self.data_bits_combo.setEnabled(True)
        self.parity_combo.setEnabled(True)
        self.stop_bits_combo.setEnabled(True)
        self.refresh_button.setEnabled(True)

        self.statusBar().showMessage("Disconnected")
        self.append_terminal("[SYSTEM] UART disconnected")

    # ---------------------------------------------------------
    # Receive Data
    # ---------------------------------------------------------

    def display_received_data(self, data):

        if self.mode_combo.currentText() == "HEX":
            display_data = " ".join(f"{byte:02X}" for byte in data)
        else:
            display_data = data.decode("utf-8", errors="replace")

        if self.timestamp_checkbox.isChecked():
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            display_data = f"[{timestamp}] RX: {display_data}"
        else:
            display_data = f"RX: {display_data}"

        self.append_terminal(display_data)

    # ---------------------------------------------------------
    # Transmit Data
    # ---------------------------------------------------------

    def send_data(self):

        if self.serial_port is None or not self.serial_port.is_open:
            return

        text = self.tx_input.text()

        if not text:
            return

        try:
            if self.mode_combo.currentText() == "HEX":
                data = bytes.fromhex(text)
            else:
                data = text.encode("utf-8")

            ending = self.newline_combo.currentText()

            if ending == "CR":
                data += b"\r"
            elif ending == "LF":
                data += b"\n"
            elif ending == "CR + LF":
                data += b"\r\n"

            self.serial_port.write(data)

            if self.mode_combo.currentText() == "HEX":
                display_data = " ".join(f"{byte:02X}" for byte in data)
            else:
                display_data = data.decode("utf-8", errors="replace")

            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

            if self.timestamp_checkbox.isChecked():
                self.append_terminal(f"[{timestamp}] TX: {display_data}")
            else:
                self.append_terminal(f"TX: {display_data}")

            self.tx_input.clear()

        except ValueError:
            QMessageBox.warning(
                self, "Invalid HEX Data",
                "Enter valid hexadecimal bytes, for example: 48 65 6C 6C 6F"
            )
        except Exception as error:
            QMessageBox.critical(
                self, "Transmit Error", str(error)
            )

    # ---------------------------------------------------------
    # Terminal Output
    # ---------------------------------------------------------

    def append_terminal(self, text):

        self.terminal.appendPlainText(text)

        scrollbar = self.terminal.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    # ---------------------------------------------------------
    # Serial Error Handling
    # ---------------------------------------------------------

    def handle_serial_error(self, error):

        self.append_terminal(f"[ERROR] {error}")
        self.statusBar().showMessage("UART read error")

        self.disconnect_serial()

    # ---------------------------------------------------------
    # Save Terminal Log
    # ---------------------------------------------------------

    def save_log(self):

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save UART Log",
            "uart_log.txt",
            "Text Files (*.txt);;All Files (*)"
        )

        if filename:
            try:
                with open(filename, "w", encoding="utf-8") as file:
                    file.write(self.terminal.toPlainText())

                QMessageBox.information(
                    self, "Saved", "UART log saved successfully."
                )

            except Exception as error:
                QMessageBox.critical(
                    self, "File Error", str(error)
                )

    # ---------------------------------------------------------
    # Application Close
    # ---------------------------------------------------------

    def closeEvent(self, event):

        self.disconnect_serial()
        event.accept()


# =============================================================
# Main
# =============================================================

if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = UartTerminal()
    window.show()

    sys.exit(app.exec())