"""
Cogito Tech — Employee Keyboard Shortcut Knowledge Test
Run: python tests/keyboard_shortcut_test.py
"""

import time

QUESTIONS = [
    # ── Windows / General PC ──────────────────────────────────────────────────
    {
        "section": "General Computer",
        "q": "What does Ctrl + C do?",
        "options": ["A) Close the window", "B) Copy the selected item", "C) Cut the selected item", "D) Create a new file"],
        "answer": "B",
    },
    {
        "section": "General Computer",
        "q": "What does Ctrl + Z do?",
        "options": ["A) Redo the last action", "B) Zoom in", "C) Undo the last action", "D) Sleep the computer"],
        "answer": "C",
    },
    {
        "section": "General Computer",
        "q": "What does Ctrl + V do?",
        "options": ["A) View file properties", "B) Paste the copied item", "C) Save the file", "D) Select all"],
        "answer": "B",
    },
    {
        "section": "General Computer",
        "q": "Which shortcut saves the current file in most apps?",
        "options": ["A) Ctrl + P", "B) Ctrl + S", "C) Ctrl + D", "D) Alt + S"],
        "answer": "B",
    },
    {
        "section": "General Computer",
        "q": "What does pressing Alt + Tab do on Windows?",
        "options": ["A) Close the current app", "B) Switch between open windows", "C) Open Task Manager", "D) Take a screenshot"],
        "answer": "B",
    },
    {
        "section": "General Computer",
        "q": "Which shortcut selects ALL content on the page / in a field?",
        "options": ["A) Ctrl + A", "B) Ctrl + F", "C) Ctrl + E", "D) Ctrl + X"],
        "answer": "A",
    },
    {
        "section": "General Computer",
        "q": "What does Ctrl + X do?",
        "options": ["A) Copy", "B) Close tab", "C) Cut the selected item", "D) Exit the app"],
        "answer": "C",
    },
    {
        "section": "General Computer",
        "q": "How do you open Task Manager quickly on Windows?",
        "options": ["A) Ctrl + Alt + Delete → Task Manager", "B) Win + T", "C) Ctrl + Shift + T", "D) Alt + F4"],
        "answer": "A",
    },

    # ── Excel / Google Sheets ─────────────────────────────────────────────────
    {
        "section": "Excel / Google Sheets",
        "q": "In Excel / Google Sheets, which key confirms a cell entry and moves down to the next row?",
        "options": ["A) Tab", "B) Escape", "C) Enter", "D) Shift + Enter"],
        "answer": "C",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "In Excel / Google Sheets, which shortcut opens the Find & Replace dialog?",
        "options": ["A) Ctrl + H", "B) Ctrl + F", "C) Ctrl + R", "D) Ctrl + G"],
        "answer": "A",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "Which shortcut moves you to the LAST used cell in a row/column in Excel?",
        "options": ["A) Ctrl + End", "B) Ctrl + Arrow key", "C) Ctrl + Home", "D) Shift + End"],
        "answer": "B",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "In Excel / Google Sheets, pressing Tab after entering data in a cell moves the cursor:",
        "options": ["A) Down to the next row", "B) To the first cell", "C) Right to the next column", "D) Up to the previous row"],
        "answer": "C",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "Which shortcut inserts today's date in an Excel / Google Sheets cell?",
        "options": ["A) Ctrl + T", "B) Ctrl + ; (semicolon)", "C) Ctrl + D", "D) Alt + D"],
        "answer": "B",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "To freeze the top row in Google Sheets you go to:",
        "options": ["A) Format → Freeze", "B) View → Freeze → 1 row", "C) Insert → Freeze row", "D) Data → Freeze"],
        "answer": "B",
    },
    {
        "section": "Excel / Google Sheets",
        "q": "In Excel / Google Sheets, Ctrl + Shift + L toggles:",
        "options": ["A) Bold text", "B) AutoFilter / Filters on columns", "C) Locked cells", "D) A new sheet"],
        "answer": "B",
    },

    # ── Google Chrome / Browser ───────────────────────────────────────────────
    {
        "section": "Browser (Chrome)",
        "q": "Which shortcut opens a new tab in Google Chrome?",
        "options": ["A) Ctrl + N", "B) Ctrl + T", "C) Ctrl + Tab", "D) Ctrl + W"],
        "answer": "B",
    },
    {
        "section": "Browser (Chrome)",
        "q": "How do you reload a web page?",
        "options": ["A) Ctrl + R or F5", "B) Ctrl + L", "C) Alt + R", "D) Ctrl + Enter"],
        "answer": "A",
    },
    {
        "section": "Browser (Chrome)",
        "q": "Which shortcut focuses the browser's address bar?",
        "options": ["A) Ctrl + D", "B) Alt + A", "C) Ctrl + L", "D) F6 only"],
        "answer": "C",
    },

    # ── Email (Gmail) ─────────────────────────────────────────────────────────
    {
        "section": "Gmail",
        "q": "In Gmail, pressing 'C' (with no text field focused) does what?",
        "options": ["A) Copies the selected email", "B) Composes a new email", "C) Clears the inbox", "D) Opens Contacts"],
        "answer": "B",
    },
    {
        "section": "Gmail",
        "q": "In Gmail, which shortcut sends the email you are composing?",
        "options": ["A) Ctrl + Enter", "B) Ctrl + S", "C) Alt + S", "D) Shift + Enter"],
        "answer": "A",
    },
]

PASS_SCORE = 70  # percent required to pass


def run_test():
    print("\n" + "="*60)
    print("  COGITO TECH — KEYBOARD SHORTCUT KNOWLEDGE TEST")
    print("="*60)
    print(f"  {len(QUESTIONS)} questions  |  Pass mark: {PASS_SCORE}%")
    print("  Type the letter of your answer (A / B / C / D) and press Enter.")
    print("="*60 + "\n")

    name = input("Your name: ").strip() or "Anonymous"
    print()

    score = 0
    wrong = []
    current_section = None
    start = time.time()

    for idx, q in enumerate(QUESTIONS, 1):
        if q["section"] != current_section:
            current_section = q["section"]
            print(f"\n── {current_section} {'─'*(48 - len(current_section))}")

        print(f"Q{idx}. {q['q']}")
        for opt in q["options"]:
            print(f"   {opt}")

        while True:
            answer = input("   Your answer: ").strip().upper()
            if answer in ("A", "B", "C", "D"):
                break
            print("   Please enter A, B, C, or D.")

        if answer == q["answer"]:
            print("   ✓ Correct!\n")
            score += 1
        else:
            correct_text = next(o for o in q["options"] if o.startswith(q["answer"]))
            print(f"   ✗ Incorrect. Correct answer: {correct_text}\n")
            wrong.append((idx, q["q"], q["answer"], correct_text))

    elapsed = int(time.time() - start)
    pct = round(score / len(QUESTIONS) * 100)
    passed = pct >= PASS_SCORE

    print("\n" + "="*60)
    print(f"  RESULTS FOR: {name}")
    print("="*60)
    print(f"  Score    : {score} / {len(QUESTIONS)} ({pct}%)")
    print(f"  Time     : {elapsed // 60}m {elapsed % 60}s")
    print(f"  Status   : {'PASSED ✓' if passed else 'FAILED ✗'}")
    print("="*60)

    if wrong:
        print("\n  Questions to review:")
        for num, question, ans, correct_text in wrong:
            print(f"  Q{num}: {question}")
            print(f"       Correct: {correct_text}")
    else:
        print("\n  Perfect score — all correct!")

    print()


if __name__ == "__main__":
    run_test()
