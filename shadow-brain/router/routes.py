"""Route definitions Laya chooses between. Laya reads these
descriptions on every request, so clearer wording = better routing."""

ROUTES = {
    "chat": "casual conversation, greetings, questions about Shadow itself, advice, or explaining something from general knowledge, with no files, code, commands or web needed",
    "coding": "programs and scripts: writing, running, testing, debugging or changing code",
        "files": "files and folders on this computer: finding, reading, organizing, or creating documents, lists, JSON or CSV data that are not programs",
    "system": "this computer itself: opening apps, running terminal commands, or checking RAM, CPU, disk or battery",
    "research": "anything the user asks to search or look up, current information, news, prices, documentation, or facts about a specific named product, model or person",
}

QUESTIONS = {
    "route": {
        "type": "choice",
        "instructions": "Which kind of help does the user need for their current message?",
        "criteria": ROUTES,
    }
}

# Asked of a message about someone's life: "when are my exams" is personal too, and
# needs an answer, not comfort. On 34 everyday messages it took wrong ones from 22 to 5.
COMFORT_QUESTIONS = {
    "comfort": {
        "type": "choice",
        "instructions": "Does the current message need comfort?",
        "criteria": {
            "yes": "the user is sad, hurt, scared, lonely, stressed, angry or guilty, or something bad happened to them or someone they love",
            "no": "a greeting, good news, small talk, a plan, a request for help with a task, or a question that asks for information",
        },
    }
}

# Asked beside the route. On 31 messages it had never seen, it read 10 of 10
# personal ones, 5 of 6 big builds and 14 of 15 ordinary ones right. The word
# lists in talk.py, now only for computers without Laya, found 2 of 24 personal ones.
KINDS = {
    "personal": "the user shares something from their own life: how they feel, or something that happened with their family, friends, partner, school or work",
    "careful": "numbers to work out: a sum, money, loan, time, marks, measurements, or a physics, maths or chemistry problem",
    "bigbuild": "build a whole app, game, website or system with several parts",
    "small": "a small coding job: one script, one function, a snippet, a simple page, an error to fix, or finding documentation",
    "ordinary": "a greeting, a request, or a question about the world, facts, advice, things to do, or Shadow itself",
}

KIND_QUESTIONS = {
    "kind": {
        "type": "choice",
        "instructions": "What kind of message is the current message?",
        "criteria": KINDS,
    }
}
