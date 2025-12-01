from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Float, Text, JSON, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector
from database import Base
import enum
import uuid

def generate_uuid():
    return str(uuid.uuid4())

# Enums
class ProjectType(enum.Enum):
    RESIDENTIAL = "RESIDENTIAL"
    COMMERCIAL = "COMMERCIAL"
    BOTH = "BOTH"

class ProjectCategory(enum.Enum):
    STANDALONE = "STANDALONE"
    TOWNSHIP = "TOWNSHIP"
    COMPLEX = "COMPLEX"

class Role(enum.Enum):
    user = "user"
    assistant = "assistant"
    system = "system"

# Models

class Project(Base):
    __tablename__ = "Project"

    id = Column(String, primary_key=True, default=generate_uuid)
    projectType = Column(Enum(ProjectType), nullable=True)
    projectName = Column(String, default="default Project Name")
    projectCategory = Column(Enum(ProjectCategory), default=ProjectCategory.STANDALONE)
    description = Column(Text, nullable=True)
    cityId = Column(String, nullable=True) # Simplified for now, assuming string ID
    localityId = Column(String, nullable=True)
    
    # Vector embedding for semantic search
    embedding = Column(Vector(1536))

    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), onupdate=func.now())

    properties = relationship("Property", back_populates="project")

class Property(Base):
    __tablename__ = "Property"

    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=True)
    bhk = Column(Integer, nullable=True) # e.g., 2 for 2BHK
    areaSqFt = Column(Float, nullable=True)
    
    projectId = Column(String, ForeignKey("Project.id"), nullable=True)
    project = relationship("Project", back_populates="properties")

    # Vector embedding for semantic search
    embedding = Column(Vector(1536))

    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), onupdate=func.now())

class User(Base):
    __tablename__ = "User"
    
    id = Column(String, primary_key=True, default=generate_uuid)
    email = Column(String, unique=True, nullable=True)
    name = Column(String, nullable=True)
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    conversations = relationship("Conversation", back_populates="user")

class Conversation(Base):
    __tablename__ = "Conversation"
    
    id = Column(String, primary_key=True, default=generate_uuid)
    title = Column(String, nullable=True)
    userId = Column(String, ForeignKey("User.id"))
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation")

class Message(Base):
    __tablename__ = "Message"
    
    id = Column(String, primary_key=True, default=generate_uuid)
    role = Column(Enum(Role))
    content = Column(Text)
    conversationId = Column(String, ForeignKey("Conversation.id"))
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    
    conversation = relationship("Conversation", back_populates="messages")
