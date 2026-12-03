from krita import Krita

from .workspace import CompactAnimation

Krita.instance().addExtension(CompactAnimation(Krita.instance()))
