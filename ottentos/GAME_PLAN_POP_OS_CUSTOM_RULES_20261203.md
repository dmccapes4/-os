# Game plan · one Pop!_OS custom rule

**Filed:** 2026-12-03  
**Callsign:** `BAHNHALSEK` ⌨️  
**Machine:** this one. Pop!_OS, GNOME Shell 46, X11. Input sources today: English (US), Greek (polytonic).  
**Not this step:** system files, an input-method engine, the Verbatim teardown, the Unifying receiver, the mini keyboard, πὗγὤγὄς, the Pi Zero 2 W, the Orange Pi, the Bambu.

---

## What a custom rule is, on this desktop

Settings → Keyboard → View and Customize Shortcuts → Custom Shortcuts → Add Shortcut.

The dialog has three fields:

| Field | What it holds |
| --- | --- |
| Name | A label you will recognize in the list. |
| Command | A program the session runs when the shortcut fires. |
| Shortcut | The key you press. Click the row, then press the key. |

One row is one key and one command. It fires in every application. It does not see the letter you typed before it. That is the whole interface. The letter-then-number behavior, where a numpad key changes the previous letter or does nothing, needs memory of that letter. We do not start there, and we do not start by writing files under `/usr`.

## The prototype

One rule, added in that dialog, that types one Greek form into whatever text field is focused. You will have made a custom rule. You will be able to use it the same day.

Proposed first row, for you to accept or change before anything is saved:

| Field | Value |
| --- | --- |
| Name | alpha, smooth, acute |
| Command | `xdotool type --clearmodifiers 'ἄ'` |
| Shortcut | a chord you pick, off the numpad. Super+G is only an example. |

The numpad stays a numpad until you decide the neighborhood. A custom rule replaces the key's ordinary job everywhere, so the first one should be a chord you do not already need.

This session is X11, which is the display `xdotool` types into. Before the row is saved, the only check is whether `xdotool` is on the machine. If it is not, the package is `xdotool`, and you run the install. I do not.

## How we add it, when you say to

1. You open the dialog you already found.
2. We look at `command -v xdotool` together. Stop there if it is missing, and you install it if you want to.
3. You fill Name and Command from the table, or from a wording you prefer.
4. You click Shortcut and press the chord.
5. You press Add.
6. You put the cursor in a text field and press the chord. The field should gain ἄ.

That is the prototype. We stop after it works.

## After it works

A few more rows of the same shape, each one a form you actually want while learning, each one a chord you choose. I will keep the `xdotool` lines ready so you are not hand-editing command syntax. You add them in the dialog.

The letter-then-number map is a later prototype, still on this Pop machine, still without a pile of system files. It waits until this one rule is yours and you ask for the next shape.

```
BAHNHALSEK ⌨️
bahn (begin), hal (this machine), sek (what follows the first rule). The dialog is Name, Command, Shortcut. The first command types one letter. The numpad is not taken. Nothing is written until you say to add the row.
 BAHNHALSEK?
```
