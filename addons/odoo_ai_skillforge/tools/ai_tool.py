# Copyright 2026 jairogelpi

from dataclasses import dataclass, field

from .schema import shape


@dataclass(frozen=True)
class Tool:
    """One thing that the AI can do in this product.

    What it does is in the method ``_tool_<name>`` of ``skillforge.tools``.
    """

    name: str
    # For the person: a text that can be translated.
    title: object
    # For the AI: what it does and when to use it.
    description: str
    input: dict = field(default_factory=shape)
    # The least that somebody needs to use it. The models behind it check it again.
    group: str = "base.group_user"
    # It only looks. Everything else is a change.
    reads: bool = False
    # It takes something away.
    destructive: bool = False
    # It opens the door to somebody, or it is the word of the person about the work of others:
    # they always say yes first.
    asks: bool = False
    # Nobody can take it back afterwards.
    lasting: bool = False
    # It is not a change to write down: it takes one back.
    unlogged: bool = False
    # SkillForge uses it by itself. No AI can ask for it by its name.
    hidden: bool = False
    # It cannot be tried first, because it calls something outside or it takes long.
    rehearse: bool = True
