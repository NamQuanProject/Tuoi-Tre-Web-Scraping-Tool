# model.py
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict


@dataclass
class MediaFile:
    url: str
    local_path: str


@dataclass
class CommentNode:
    commentId: str
    author: Optional[str]
    text: str
    date: Optional[str]
    reactions: Dict[str, int]
    replies: List["CommentNode"]


@dataclass
class PostRecord:
    postId: str
    url: str
    title: str
    content_text: str
    content_html: str
    author: Optional[str]
    date: Optional[str]
    category: Optional[str]
    audio: Optional[MediaFile]
    images: List[MediaFile]
    post_reactions: Dict[str, int]
    comments: List[CommentNode]
