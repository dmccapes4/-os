"""NetworkManager command builder and the system-screen Wi-Fi list."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

MENU_DIR = Path(__file__).resolve().parents[1] / "menu"
if str(MENU_DIR) not in sys.path:
    sys.path.insert(0, str(MENU_DIR))

from wifi_nm import (  # noqa: E402
    SavedWifi,
    WifiInputError,
    WifiKeyboard,
    best_visible,
    boot_list,
    insert_saved,
    move_items,
    nmcli_save_commands,
    parse_connection_rows,
    parse_scan,
    plan_add,
    plan_delete,
    plan_once,
    plan_reorder,
    priorities_from_top,
    privilege_wrap,
    scrub,
    split_terse,
    validate_wifi,
)


IPHONE = "Dylan McCapes's iPhone"
SAVED = [
    SavedWifi("preconfigured", "Twinkle", True, 100),
    SavedWifi(IPHONE, IPHONE, True, 20),
]


class TestNmcliArgs(unittest.TestCase):
    def test_ssid_with_apostrophe_is_one_argument(self) -> None:
        save, up = nmcli_save_commands(IPHONE, "groovy-tunes", activate=True)
        self.assertEqual(save[0], "nmcli")
        self.assertNotIn("sh", save)
        self.assertNotIn("-c", save)
        self.assertEqual(save[save.index("con-name") + 1], IPHONE)
        self.assertEqual(save[save.index("802-11-wireless.ssid") + 1], IPHONE)
        self.assertEqual(save[save.index("wifi-sec.psk") + 1], "groovy-tunes")
        self.assertEqual(up, ["nmcli", "connection", "up", IPHONE, "ifname", "wlan0"])

    def test_existing_profile_is_modified_without_connecting(self) -> None:
        commands = nmcli_save_commands("Twinkle", "eightchar", existing_name="preconfigured", priority=100)
        self.assertEqual(len(commands), 1)
        save = commands[0]
        self.assertEqual(save[:4], ["nmcli", "connection", "modify", "preconfigured"])
        self.assertNotIn("add", save)
        self.assertNotIn("up", save)
        self.assertEqual(save[save.index("connection.autoconnect-priority") + 1], "100")

    def test_empty_ssid_and_short_psk_are_rejected(self) -> None:
        with self.assertRaises(WifiInputError):
            validate_wifi("   ", "groovy-tunes")
        with self.assertRaises(WifiInputError):
            validate_wifi("Twinkle", "short")
        with self.assertRaises(WifiInputError):
            nmcli_save_commands(IPHONE, "nope")

    def test_sudo_wrap_is_an_argument_list(self) -> None:
        wrapped = privilege_wrap(["nmcli", "connection", "show"])
        self.assertEqual(wrapped[0], "sudo")
        self.assertIn("-n", wrapped)
        self.assertEqual(wrapped[-3:], ["nmcli", "connection", "show"])

    def test_status_text_drops_the_password(self) -> None:
        self.assertEqual(scrub("secrets: groovy-tunes", "groovy-tunes"), "secrets: ••••")

    def test_terse_split_keeps_escaped_colon(self) -> None:
        self.assertEqual(split_terse(r"preconfigured:Twinkle"), ["preconfigured", "Twinkle"])
        self.assertEqual(split_terse(r"once\:Cafe:802-11-wireless:no:0"), ["once:Cafe", "802-11-wireless", "no", "0"])


class TestBootOrder(unittest.TestCase):
    def test_canonical_order_is_twinkle_then_iphone_then_krotoa(self) -> None:
        ordered = insert_saved(["Twinkle", IPHONE], "Krotoa")
        self.assertEqual(ordered, ["Twinkle", IPHONE, "Krotoa"])
        self.assertEqual(priorities_from_top(3), [100, 90, 80])

    def test_adding_krotoa_renumbers_and_does_not_connect(self) -> None:
        commands = plan_add(SAVED, "Krotoa", "eightchars")
        flat = [arg for command in commands for arg in command]
        self.assertNotIn("up", flat)
        self.assertEqual(commands[0][commands[0].index("con-name") + 1], "Krotoa")
        self.assertEqual(commands[0][commands[0].index("connection.autoconnect-priority") + 1], "80")
        self.assertEqual(commands[1][:4], ["nmcli", "connection", "modify", IPHONE])
        self.assertEqual(commands[1][-1], "90")

    def test_iphone_slots_between_twinkle_and_krotoa(self) -> None:
        items = [
            SavedWifi("preconfigured", "Twinkle", True, 100),
            SavedWifi("Krotoa", "Krotoa", True, 80),
        ]
        commands = plan_add(items, IPHONE, "groovy-tunes")
        self.assertEqual(commands[0][commands[0].index("connection.autoconnect-priority") + 1], "90")
        self.assertNotIn("up", [arg for command in commands for arg in command])

    def test_best_visible_prefers_twinkle(self) -> None:
        items = boot_list([
            SavedWifi("Krotoa", "Krotoa", True, 80),
            SavedWifi(IPHONE, IPHONE, True, 90),
            SavedWifi("preconfigured", "Twinkle", True, 100),
            SavedWifi("once:Cafe", "Cafe", False, 0),
        ])
        self.assertEqual([item.ssid for item in items], ["Twinkle", IPHONE, "Krotoa"])
        chosen = best_visible(items, {"Krotoa", IPHONE})
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen.ssid, IPHONE)

    def test_reorder_follows_the_network(self) -> None:
        items = [
            SavedWifi("preconfigured", "Twinkle", True, 100),
            SavedWifi(IPHONE, IPHONE, True, 90),
            SavedWifi("Krotoa", "Krotoa", True, 80),
        ]
        ordered, index = move_items(items, 2, -1)
        self.assertEqual([item.ssid for item in ordered], ["Twinkle", "Krotoa", IPHONE])
        self.assertEqual(index, 1)
        self.assertEqual([item.priority for item in ordered], [100, 90, 80])
        _same, new_index, commands = plan_reorder(items, 0, -1)
        self.assertEqual(commands, [])
        self.assertEqual(new_index, 0)

    def test_once_connects_and_stays_off_the_boot_list(self) -> None:
        commands = plan_once("Cafe Guest", "eightchars")
        save, up = commands
        self.assertEqual(save[save.index("con-name") + 1], "once:Cafe Guest")
        self.assertEqual(save[save.index("connection.autoconnect") + 1], "no")
        self.assertEqual(up[:4], ["nmcli", "connection", "up", "once:Cafe Guest"])

    def test_delete_removes_and_renumbers(self) -> None:
        items = [
            SavedWifi("preconfigured", "Twinkle", True, 100),
            SavedWifi(IPHONE, IPHONE, True, 90),
        ]
        commands = plan_delete(items, 0)
        self.assertEqual(commands[0], ["nmcli", "connection", "delete", "preconfigured"])
        self.assertEqual(commands[1][-1], "100")

    def test_scan_and_connection_rows(self) -> None:
        rows = parse_connection_rows(
            "preconfigured:802-11-wireless:yes:100\n"
            "Dylan McCapes's iPhone:802-11-wireless:yes:20\n"
            r"once\:Cafe:802-11-wireless:no:0" + "\n"
            "lo:loopback:no:0\n"
        )
        self.assertEqual(rows[0], ("preconfigured", "802-11-wireless", True, 100))
        self.assertEqual(rows[2][0], "once:Cafe")
        self.assertFalse(rows[2][2])
        self.assertEqual(parse_scan("Twinkle\n\nKrotoa\nTwinkle\n"), ["Twinkle", "Krotoa"])


class TestWifiKeyboard(unittest.TestCase):
    def test_shift_space_apostrophe_and_backspace(self) -> None:
        kb = WifiKeyboard()
        kb.row, kb.col = 2, 2
        kb.shifted = True
        kb.activate()
        self.assertEqual(kb.ssid, "D")
        self.assertFalse(kb.shifted)
        kb.row, kb.col = 4, 0
        kb.activate()
        self.assertEqual(kb.ssid, "D ")
        kb.row, kb.col = 2, 9
        kb.activate()
        self.assertEqual(kb.ssid, "D '")
        kb.backspace()
        self.assertEqual(kb.ssid, "D ")

    def test_password_field_is_masked_until_reveal(self) -> None:
        kb = WifiKeyboard(password="groovy-tunes", field=1)
        self.assertEqual(kb.display_password(), "•" * len("groovy-tunes"))
        self.assertNotIn("groovy", kb.display_password())
        kb.reveal = True
        self.assertEqual(kb.display_password(), "groovy-tunes")

    def test_locked_ssid_stays_on_the_password(self) -> None:
        kb = WifiKeyboard(ssid="Krotoa", field=1, ssid_locked=True)
        kb.switch_field(-1)
        self.assertEqual(kb.field, 1)

    def test_fields_stop_at_wifi_limits(self) -> None:
        kb = WifiKeyboard()
        kb._set_active("s" * 40)
        self.assertEqual(len(kb.ssid), 32)
        kb.switch_field(1)
        kb._set_active("p" * 80)
        self.assertEqual(len(kb.password), 63)

    def test_dpad_wraps_and_clamps_onto_the_action_row(self) -> None:
        kb = WifiKeyboard(row=1, col=9)
        kb.move(1, 0)
        self.assertEqual((kb.row, kb.col), (1, 0))
        kb.col = 9
        kb.move(0, 3)
        self.assertEqual(kb.row, 4)
        self.assertLess(kb.col, 3)
