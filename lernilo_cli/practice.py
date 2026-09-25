import asyncio
import json

import websockets
from rich import print as rich_print
from rich.tree import Tree
from websockets import ConnectionClosedOK

from .connection import RefreshTokenSession
from .shared import load_session, handle_response


def raises_error(func, exceptions):
    try:
        func()
    except exceptions:
        return True

    return False


def print_content_source_sentences(sentences):
    for sentence in sentences:
        print()
        tree = Tree(f"[green]{sentence["content"]}[/] by [red]{sentence["author"]}[/]")

        for translation in sentence.get("translations", ()):
            tree.add(
                f"[blue]{translation["lang"]}[/]"
                f" [green]{translation["content"]}[/]"
                f" by [red]{translation["author"]}[/]"
            )

        rich_print(tree)


class Practice:
    def __init__(self, session: RefreshTokenSession, timeout: int):
        self.url = f"ws://{session.base_url}/course/practice"
        self.headers = {"Authorization": f"Bearer {session.access_token}"}
        self.timeout = timeout

        self.session = session

    def print_content_source(self, sentence_ids, translation_ids):
        def print_information(data):
            if sentences := data["sentences"]:
                print("\nUsed sentences:")

                print_content_source_sentences(sentences)

            print()

            if translations := data["translations"]:
                print("Used translations:")

                print_content_source_sentences(translations)

                print()

        r = self.session.get(
            "/course/content-information",
            params={"sentence_ids": sentence_ids, "translation_ids": translation_ids}
        )
        handle_response(r, print_information)

    def ask_question(self, index, total, payload):
        print(f"Question {index + 1}/{total}")

        match payload:
            case {"type": "multiple_choice", "question": question, "options": options,
                  "content_information": content_information}:
                print(question)

                index_len = len(str(len(options)))
                for i, option in enumerate(options):
                    print(f"[{i + 1:>{index_len}}] {option}")

                while True:
                    answer = input(">>> ")
                    if not raises_error(lambda: int(answer), ValueError) and 0 < int(answer) <= len(options):
                        break

                    if answer == "_info":
                        self.print_content_source(**content_information)

                    print("Please retry:")

                return int(answer) - 1

            case {"type": "word_missing", "question": question, "text_parts": text_parts,
                  "content_information": content_information}:
                print(question)
                print("_____".join(text_parts))

                while True:
                    answer = input(">>> ")
                    if answer == "_info":
                        self.print_content_source(**content_information)
                    else:
                        return answer

            case _:
                raise TypeError(f"Invalid question: {payload}")

    async def start(self):
        print(f"Connecting to {self.url} ...")

        try:
            async with websockets.connect(self.url, additional_headers=self.headers) as ws:
                while True:
                    message = json.loads(await asyncio.wait_for(ws.recv(), timeout=self.timeout))

                    match message:
                        case {"type": "question", "question_id": question_id, "total": total, "payload": payload}:
                            print()
                            answer = self.ask_question(question_id, total, payload)
                            await ws.send(json.dumps({"type": "answer", "question_id": question_id, "answer": answer}))

                        case {"type": "feedback", "correct": correct, "correct_answer": correct_answer}:  # question_id
                            if correct:
                                print("Correct!")
                            else:
                                print(f"Incorrect. Correct: {correct_answer}")

                        case {"type": "finish"}:
                            pass

                        case {"type": "unit_done", "course_finished": course_finished}:
                            if course_finished:
                                print("Course finished!")
                            else:
                                print("New Unit unlocked!")

                        case _:
                            raise TypeError(f"Invalid message: {message}")

        except ConnectionClosedOK:
            print("Connection closed.")


def main(timeout: int):
    session = load_session()
    session.renew_tokens(access_token=True)

    return asyncio.run(Practice(session, timeout).start())
