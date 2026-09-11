import asyncio
import json

import websockets
from websockets import ConnectionClosedOK

from .shared import load_session


def raises_error(func, exceptions):
    try:
        func()
    except exceptions:
        return True

    return False


def ask_question(index, total, payload):
    print(f"Question {index + 1}/{total}")

    match payload:
        case {"type": "multiple_choice", "question": question, "options": options}:
            print(question)

            index_len = len(str(len(options)))
            for i, option in enumerate(options):
                print(f"[{i + 1:>{index_len}}] {option}")

            while True:
                answer = input(">>> ")
                if not raises_error(lambda: int(answer), ValueError) and 0 < int(answer) <= len(options):
                    break

                print("Please retry:")

            return int(answer) - 1

        case {"type": "word_missing", "question": question, "text_parts": text_parts}:
            print(question)
            print("_____".join(text_parts))

            answer = input(">>> ")
            return answer

        case _:
            raise TypeError(f"Invalid question: {payload}")


async def _connect_and_receive(ws_url: str, headers: dict[str, str], timeout: int):
    print(f"Connecting to {ws_url} ...")

    try:
        async with websockets.connect(ws_url, additional_headers=headers) as ws:
            while True:
                message = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))

                match message:
                    case {"type": "question", "question_id": question_id, "total": total, "payload": payload}:
                        print()
                        answer = ask_question(question_id, total, payload)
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

    ws_url = f"ws://{session.base_url}/course/practice"

    headers: dict[str, str] = {"Authorization": f"Bearer {session.access_token}"}

    return asyncio.run(_connect_and_receive(ws_url, headers, timeout))
