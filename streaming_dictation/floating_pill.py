"""
Professional low-contrast macOS Cocoa floating pill overlay.
Layout:
  [ 2-Line Bottom-Aligned Live Speech Text ] | [ ⏹ Stop ] [ ✕ ]
Features:
  - 2-line continuous vertical scrolling (new lines push upward, newest words at the bottom)
  - Earlier context remains visible on the top line
  - Low-contrast, refined Apple-native dark HUD aesthetics
  - Controls on the right
  - Completely silent (no clicks or chimes)
"""

import sys
import threading
import warnings
import textwrap
from typing import Optional
import objc

# Suppress harmless PyObjC CGColor pointer warnings
warnings.filterwarnings("ignore", category=objc.ObjCPointerWarning)

from Foundation import NSObject, NSAttributedString
from AppKit import (
    NSApplication, NSApp, NSPanel, NSColor, NSButton,
    NSBackingStoreBuffered, NSWindowStyleMaskBorderless,
    NSRect, NSPoint, NSSize, NSScreen, NSFont, NSTextField,
    NSVisualEffectView, NSVisualEffectBlendingModeBehindWindow,
    NSVisualEffectMaterialHUDWindow, NSVisualEffectStateActive,
    NSFontWeightMedium, NSFontWeightSemibold, NSForegroundColorAttributeName,
    NSFontAttributeName, NSBox
)
from PyObjCTools import AppHelper

class ActionBridge(NSObject):
    toggle_cb = objc.ivar()
    quit_cb = objc.ivar()

    def initWithCallbacks_quitCb_(self, toggle_cb, quit_cb):
        self = objc.super(ActionBridge, self).init()
        if self is None:
            return None
        self.toggle_cb = toggle_cb
        self.quit_cb = quit_cb
        return self

    def toggleClicked_(self, sender):
        if self.toggle_cb:
            self.toggle_cb()

    def quitClicked_(self, sender):
        if self.quit_cb:
            self.quit_cb()


class FloatingPillWindow:
    def __init__(self, start_visible: bool = False):
        self.app = NSApplication.sharedApplication()
        self.app.setActivationPolicy_(1)  # NSApplicationActivationPolicyAccessory

        # Proportions: 640px wide by 74px high (comfortable for 2 lines of speech)
        screen = NSScreen.mainScreen().frame()
        self.width = 640.0
        self.height = 74.0
        x = (screen.size.width - self.width) / 2.0
        y = 100.0  # Floating cleanly above dock

        frame = NSRect(NSPoint(x, y), NSSize(self.width, self.height))
        self.panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False
        )
        self.panel.setLevel_(1000)  # Always on top of all windows
        self.panel.setOpaque_(False)
        self.panel.setBackgroundColor_(NSColor.clearColor())
        self.panel.setHasShadow_(True)
        self.panel.setMovableByWindowBackground_(True)
        
        # Ensure window appears across all virtual desktops and full-screen spaces
        try:
            from AppKit import (
                NSWindowCollectionBehaviorCanJoinAllSpaces,
                NSWindowCollectionBehaviorFullScreenAuxiliary,
                NSWindowCollectionBehaviorStationary
            )
            self.panel.setCollectionBehavior_(
                NSWindowCollectionBehaviorCanJoinAllSpaces |
                NSWindowCollectionBehaviorFullScreenAuxiliary |
                NSWindowCollectionBehaviorStationary
            )
        except Exception:
            pass

        # 1. Low-Contrast Frosted Glass Pill
        self.effect = NSVisualEffectView.alloc().initWithFrame_(self.panel.contentView().bounds())
        self.effect.setMaterial_(NSVisualEffectMaterialHUDWindow)
        self.effect.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
        self.effect.setState_(NSVisualEffectStateActive)
        self.effect.setWantsLayer_(True)
        self.effect.layer().setCornerRadius_(self.height / 2.0)
        self.effect.layer().setMasksToBounds_(True)
        # Subtle 1px translucent border (8% opacity)
        self.effect.layer().setBorderWidth_(1.0)
        self.effect.layer().setBorderColor_(
            NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.08).CGColor()
        )
        self.panel.contentView().addSubview_(self.effect)

        # Bridge for callbacks
        self.bridge = ActionBridge.alloc().initWithCallbacks_quitCb_(
            self._on_action_clicked,
            self._on_quit_clicked
        )

        # 2. 2-Line Live Speech Text Field (Left side: X=22 to X=505, Height=46)
        lbl_x = 22.0
        lbl_width = 485.0
        lbl_height = 46.0
        lbl_y = (self.height - lbl_height) / 2.0
        self.label = NSTextField.alloc().initWithFrame_(
            NSRect(NSPoint(lbl_x, lbl_y), NSSize(lbl_width, lbl_height))
        )
        self.label.setBezeled_(False)
        self.label.setDrawsBackground_(False)
        self.label.setEditable_(False)
        self.label.setSelectable_(False)
        self.label.cell().setWraps_(True)
        self.label.cell().setScrollable_(False)
        self.label.setMaximumNumberOfLines_(2)
        self.effect.addSubview_(self.label)

        # 3. Subtle Vertical Separator Divider (Right side: X=514)
        div_x = 514.0
        div_height = 32.0
        div_y = (self.height - div_height) / 2.0
        self.divider = NSBox.alloc().initWithFrame_(
            NSRect(NSPoint(div_x, div_y), NSSize(1.0, div_height))
        )
        self.divider.setBoxType_(2)  # NSBoxCustom
        self.divider.setBorderColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.08))
        self.divider.setFillColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.08))
        self.effect.addSubview_(self.divider)

        # 4. Action Capsule Button on the Right (X=526, Width=74, Height=32)
        btn_x = 526.0
        btn_width, btn_height = 74.0, 32.0
        btn_y = (self.height - btn_height) / 2.0
        self.btn = NSButton.alloc().initWithFrame_(
            NSRect(NSPoint(btn_x, btn_y), NSSize(btn_width, btn_height))
        )
        self.btn.setBordered_(False)
        self.btn.setWantsLayer_(True)
        self.btn.layer().setCornerRadius_(btn_height / 2.0)
        self.btn.layer().setMasksToBounds_(True)
        self.btn.setTarget_(self.bridge)
        self.btn.setAction_("toggleClicked:")
        self.effect.addSubview_(self.btn)

        # 5. Muted Circular Close [✕] Button (Far right: X=608, Size=20)
        close_size = 20.0
        close_x = self.width - close_size - 12.0
        close_y = (self.height - close_size) / 2.0
        self.close_btn = NSButton.alloc().initWithFrame_(
            NSRect(NSPoint(close_x, close_y), NSSize(close_size, close_size))
        )
        self.close_btn.setBordered_(False)
        self.close_btn.setWantsLayer_(True)
        self.close_btn.layer().setCornerRadius_(close_size / 2.0)
        self.close_btn.layer().setMasksToBounds_(True)
        self.close_btn.layer().setBackgroundColor_(
            NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.04).CGColor()
        )
        self._style_close_button()
        self.close_btn.setTarget_(self.bridge)
        self.close_btn.setAction_("quitClicked:")
        self.effect.addSubview_(self.close_btn)

        # Set Initial State
        self._set_idle_ui_state()

        if start_visible:
            self.panel.orderFrontRegardless()
            self.panel.makeKeyAndOrderFront_(None)
            self.app.activateIgnoringOtherApps_(True)
        else:
            self.panel.orderOut_(None)

        # Signal ready to parent process
        sys.stdout.write("READY\n")
        sys.stdout.flush()

        threading.Thread(target=self._stdin_listener, daemon=True).start()

    def _style_button(self, text: str, bg_color: NSColor, text_color: NSColor):
        """Applies soft, low-contrast typography and background to the action capsule."""
        self.btn.layer().setBackgroundColor_(bg_color.CGColor())
        font = NSFont.systemFontOfSize_weight_(12.0, NSFontWeightSemibold)
        attrs = {
            NSForegroundColorAttributeName: text_color,
            NSFontAttributeName: font
        }
        attr_title = NSAttributedString.alloc().initWithString_attributes_(text, attrs)
        self.btn.setAttributedTitle_(attr_title)

    def _style_close_button(self):
        font = NSFont.systemFontOfSize_weight_(10.5, NSFontWeightMedium)
        attrs = {
            NSForegroundColorAttributeName: NSColor.colorWithCalibratedWhite_alpha_(0.50, 1.0),
            NSFontAttributeName: font
        }
        attr_title = NSAttributedString.alloc().initWithString_attributes_("✕", attrs)
        self.close_btn.setAttributedTitle_(attr_title)

    def _set_idle_ui_state(self):
        # Muted translucent dark capsule for Start
        bg_idle = NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.10)
        fg_idle = NSColor.colorWithCalibratedWhite_alpha_(0.85, 1.0)
        self._style_button("🎙 Start", bg_idle, fg_idle)
        
        # Soft 2-line idle hint
        font_regular = NSFont.systemFontOfSize_weight_(12.5, NSFontWeightMedium)
        attrs = {
            NSForegroundColorAttributeName: NSColor.colorWithCalibratedWhite_alpha_(0.65, 1.0),
            NSFontAttributeName: font_regular
        }
        self.label.setAttributedStringValue_(
            NSAttributedString.alloc().initWithString_attributes_(
                "Ready to dictate\nClick Start or press Cmd+Shift+D", attrs
            )
        )

    def _set_listening_ui_state(self):
        # Soft, low-contrast muted red for Stop
        bg_stop = NSColor.colorWithRed_green_blue_alpha_(0.80, 0.26, 0.28, 0.85)
        fg_stop = NSColor.whiteColor()
        self._style_button("⏹ Stop", bg_stop, fg_stop)

        font_medium = NSFont.systemFontOfSize_weight_(12.5, NSFontWeightMedium)
        attrs = {
            NSForegroundColorAttributeName: NSColor.colorWithRed_green_blue_alpha_(0.92, 0.65, 0.65, 0.9),
            NSFontAttributeName: font_medium
        }
        self.label.setAttributedStringValue_(
            NSAttributedString.alloc().initWithString_attributes_(
                "🎙️ Listening... speak naturally\n(Press Enter or click Stop to finish)", attrs
            )
        )

    def _on_action_clicked(self):
        sys.stdout.write("TOGGLE\n")
        sys.stdout.flush()

    def _on_quit_clicked(self):
        sys.stdout.write("QUIT\n")
        sys.stdout.flush()
        AppHelper.stopEventLoop()
        sys.exit(0)

    def _stdin_listener(self):
        """Reads status commands from parent dictation process."""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue

            if line == "SHOW" or line == "STATE:LISTENING":
                AppHelper.callAfter(self._show_listening_ui)
            elif line == "SHOW_IDLE":
                AppHelper.callAfter(self._show_idle_ui)
            elif line == "HIDE" or line == "STATE:IDLE":
                AppHelper.callAfter(self._hide_ui)
            elif line.startswith("PREVIEW:"):
                text = line[8:]
                AppHelper.callAfter(self._update_preview_ui, text)
            elif line.startswith("COPIED:"):
                text = line[7:]
                AppHelper.callAfter(self._show_copied_ui, text)
            elif line == "QUIT":
                AppHelper.callAfter(self._on_quit_clicked)
                break

    def _show_listening_ui(self):
        self._set_listening_ui_state()
        self.panel.orderFrontRegardless()
        self.panel.makeKeyAndOrderFront_(None)
        self.app.activateIgnoringOtherApps_(True)

    def _show_idle_ui(self):
        self._set_idle_ui_state()
        self.panel.orderFrontRegardless()
        self.panel.makeKeyAndOrderFront_(None)
        self.app.activateIgnoringOtherApps_(True)

    def _wrap_text_to_lines(self, text: str, max_width: float = 480.0, font: Optional[NSFont] = None) -> list:
        """Wraps text based on exact Apple system font pixel dimensions to fill the capsule horizontally."""
        if font is None:
            font = NSFont.systemFontOfSize_weight_(13.5, NSFontWeightMedium)
        attrs = {NSFontAttributeName: font}
        
        words = text.strip().split()
        if not words:
            return []
            
        def measure(s: str) -> float:
            return NSAttributedString.alloc().initWithString_attributes_(s, attrs).size().width
            
        lines = []
        current_line = []
        for word in words:
            candidate = " ".join(current_line + [word])
            if measure(candidate) <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                    current_line = [word]
                else:
                    lines.append(word)
                    current_line = []
        if current_line:
            lines.append(" ".join(current_line))
        return lines

    def _update_preview_ui(self, text):
        """
        Displays live speech formatted into 2 lines.
        Fills the entire capsule width horizontally using font metrics.
        Scrolls vertically to the bottom:
          Line 1: Earlier context
          Line 2: Newest live words
        """
        clean_text = text.strip()
        if not clean_text:
            return

        font = NSFont.systemFontOfSize_weight_(13.5, NSFontWeightMedium)
        wrapped_lines = self._wrap_text_to_lines(clean_text, max_width=480.0, font=font)
        if not wrapped_lines:
            return

        if len(wrapped_lines) == 1:
            display_text = wrapped_lines[0]
        else:
            # Bottom-aligned: always display the LAST 2 lines
            display_text = wrapped_lines[-2] + "\n" + wrapped_lines[-1]

        attrs = {
            NSForegroundColorAttributeName: NSColor.colorWithCalibratedWhite_alpha_(0.92, 1.0),
            NSFontAttributeName: font
        }
        self.label.setAttributedStringValue_(
            NSAttributedString.alloc().initWithString_attributes_(display_text, attrs)
        )

    def _show_copied_ui(self, text):
        self._set_idle_ui_state()
        clean_text = text.strip()
        
        font = NSFont.systemFontOfSize_weight_(12.5, NSFontWeightSemibold)
        wrapped = self._wrap_text_to_lines(f"✓ Copied: \"{clean_text}\"", max_width=480.0, font=font)
        if len(wrapped) <= 1:
            display_text = (wrapped[0] if wrapped else "✓ Copied") + "\n(Ready to paste with Cmd+V)"
        else:
            display_text = wrapped[-2] + "\n" + wrapped[-1]

        attrs = {
            NSForegroundColorAttributeName: NSColor.colorWithRed_green_blue_alpha_(0.40, 0.82, 0.55, 0.95),
            NSFontAttributeName: font
        }
        self.label.setAttributedStringValue_(
            NSAttributedString.alloc().initWithString_attributes_(display_text, attrs)
        )

    def _hide_ui(self):
        self.panel.orderOut_(None)

    def run(self):
        self.app.run()


def main():
    start_visible = "--visible" in sys.argv
    pill = FloatingPillWindow(start_visible=start_visible)
    pill.run()

if __name__ == "__main__":
    main()
