"""
MongoDB Report Consolidation Tool for Crew AI
A custom tool that consolidates string inputs into reports using MongoDB as knowledge source
"""

from crewai.tools import tool
from typing import List, Dict, Any, Optional
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, PyMongoError
import os
from datetime import datetime
import json


class MongoDBReportManager:
    """Manages MongoDB connections and report operations"""
    
    def __init__(self):
        self.client = None
        self.db = None
        self.collection = None
        self._connect()
    
    def _connect(self):
        """Establish connection to MongoDB"""
        try:
            # Get MongoDB connection string from environment variables
            connection_string = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
            db_name = os.getenv('MONGODB_DB_NAME', 'creaitool_reports')
            collection_name = os.getenv('MONGODB_COLLECTION_NAME', 'consolidated_reports')
            
            self.client = MongoClient(connection_string)
            # Test the connection
            self.client.admin.command('ping')
            
            self.db = self.client[db_name]
            self.collection = self.db[collection_name]
            
        except ConnectionFailure as e:
            raise ConnectionError(f"Failed to connect to MongoDB: {str(e)}")
        except Exception as e:
            raise Exception(f"MongoDB setup error: {str(e)}")
    
    def store_report(self, report_data: Dict[str, Any]) -> str:
        """Store a consolidated report in MongoDB"""
        try:
            report_data['created_at'] = datetime.utcnow()
            report_data['updated_at'] = datetime.utcnow()
            
            result = self.collection.insert_one(report_data)
            return str(result.inserted_id)
        
        except PyMongoError as e:
            raise Exception(f"Failed to store report: {str(e)}")
    
    def get_similar_reports(self, keywords: List[str], limit: int = 5) -> List[Dict]:
        """Retrieve similar reports based on keywords"""
        try:
            # Create text search query
            search_query = " ".join(keywords)
            
            # Search in title, summary, and source_strings fields
            query = {
                "$or": [
                    {"title": {"$regex": search_query, "$options": "i"}},
                    {"summary": {"$regex": search_query, "$options": "i"}},
                    {"source_strings": {"$elemMatch": {"$regex": search_query, "$options": "i"}}}
                ]
            }
            
            results = list(self.collection.find(query).sort("created_at", -1).limit(limit))
            
            # Convert ObjectId to string for JSON serialization
            for result in results:
                result['_id'] = str(result['_id'])
                
            return results
        
        except PyMongoError as e:
            raise Exception(f"Failed to retrieve similar reports: {str(e)}")
    
    def close_connection(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()


@tool("Consolidate Strings into Report")
def consolidate_strings_report(string_list: List[str], report_title: Optional[str] = None) -> str:
    """
    Consolidate a list of strings into a single concise report using MongoDB as knowledge source.
    
    Args:
        string_list: A list of strings to consolidate into a report
        report_title: Optional title for the report
        
    Returns:
        str: A consolidated report with insights from MongoDB knowledge base
        
    Raises:
        ValueError: If the input is not a list or is empty
    """
    try:
        if not isinstance(string_list, list):
            raise ValueError("Input must be a list of strings")
        
        if not string_list:
            raise ValueError("Input list cannot be empty")
        
        # Validate that all items are strings
        for item in string_list:
            if not isinstance(item, str):
                raise ValueError(f"All items must be strings, got {type(item)} for value {item}")
        
        # Initialize MongoDB manager
        mongo_manager = MongoDBReportManager()
        
        try:
            # Extract keywords for knowledge base search
            keywords = []
            for text in string_list:
                # Simple keyword extraction - split and filter meaningful words
                words = [word.strip().lower() for word in text.split() 
                        if len(word.strip()) > 3 and word.strip().isalpha()]
                keywords.extend(words[:3])  # Take first 3 meaningful words from each string
            
            # Remove duplicates and limit keywords
            keywords = list(set(keywords))[:10]
            
            # Search for similar reports in knowledge base
            similar_reports = mongo_manager.get_similar_reports(keywords)
            
            # Generate consolidated report
            report_title = report_title or f"Consolidated Report - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            
            # Analyze and consolidate the strings
            consolidated_summary = _generate_consolidated_summary(string_list, similar_reports)
            
            # Create report structure
            report_data = {
                "title": report_title,
                "source_strings": string_list,
                "summary": consolidated_summary,
                "keywords": keywords,
                "similar_reports_count": len(similar_reports),
                "insights_from_knowledge_base": _extract_insights_from_similar_reports(similar_reports)
            }
            
            # Store the new report in MongoDB
            report_id = mongo_manager.store_report(report_data)
            
            # Format final report
            final_report = f"""
📊 CONSOLIDATED REPORT: {report_title}
{'=' * 60}

📝 SUMMARY:
{consolidated_summary}

🔍 SOURCE INPUTS ({len(string_list)} items):
{_format_source_strings(string_list)}

💡 KNOWLEDGE BASE INSIGHTS:
{report_data['insights_from_knowledge_base']}

🏷️  KEY THEMES: {', '.join(keywords[:5])}
📅 Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
🆔 Report ID: {report_id}
            """
            
            return final_report.strip()
            
        finally:
            mongo_manager.close_connection()
            
    except Exception as e:
        return f"Error consolidating report: {str(e)}"


def _generate_consolidated_summary(strings: List[str], similar_reports: List[Dict]) -> str:
    """Generate a consolidated summary from input strings and knowledge base"""
    # Count string lengths and analyze content
    total_chars = sum(len(s) for s in strings)
    avg_length = total_chars // len(strings)
    
    # Simple content analysis
    all_text = " ".join(strings).lower()
    common_words = {}
    for word in all_text.split():
        if len(word) > 3 and word.isalpha():
            common_words[word] = common_words.get(word, 0) + 1
    
    # Get top themes
    top_themes = sorted(common_words.items(), key=lambda x: x[1], reverse=True)[:5]
    theme_text = ", ".join([theme[0] for theme in top_themes])
    
    # Incorporate insights from similar reports
    kb_context = ""
    if similar_reports:
        kb_context = f" Based on {len(similar_reports)} similar reports in the knowledge base, "
        if len(similar_reports) >= 3:
            kb_context += "this appears to be a recurring theme with established patterns."
        else:
            kb_context += "this represents a less common but notable pattern."
    
    summary = f"""This consolidated report analyzes {len(strings)} input strings with an average length of {avg_length} characters. 
The primary themes identified include: {theme_text}. {kb_context}
The content suggests a focus on operational or analytical information that requires structured consolidation for better understanding and decision-making."""
    
    return summary


def _extract_insights_from_similar_reports(similar_reports: List[Dict]) -> str:
    """Extract insights from similar reports in the knowledge base"""
    if not similar_reports:
        return "No similar reports found in knowledge base. This appears to be a unique consolidation request."
    
    insights = []
    insights.append(f"Found {len(similar_reports)} similar reports in the knowledge base:")
    
    for i, report in enumerate(similar_reports[:3], 1):  # Show top 3
        title = report.get('title', 'Untitled Report')
        created = report.get('created_at', 'Unknown date')
        if isinstance(created, datetime):
            created = created.strftime('%Y-%m-%d')
        
        insights.append(f"{i}. {title} (Created: {created})")
    
    if len(similar_reports) > 3:
        insights.append(f"... and {len(similar_reports) - 3} more similar reports")
    
    insights.append("\nThis suggests the topic has been analyzed before, indicating its importance or recurring nature.")
    
    return "\n".join(insights)


def _format_source_strings(strings: List[str]) -> str:
    """Format source strings for display in the report"""
    formatted = []
    for i, string in enumerate(strings, 1):
        preview = string[:100] + "..." if len(string) > 100 else string
        formatted.append(f"{i}. {preview}")
    
    return "\n".join(formatted)


@tool("Search Knowledge Base")
def search_knowledge_base(keywords: List[str], limit: int = 10) -> str:
    """
    Search the MongoDB knowledge base for reports matching given keywords.
    
    Args:
        keywords: List of keywords to search for
        limit: Maximum number of results to return (default: 10)
        
    Returns:
        str: Formatted search results from the knowledge base
    """
    try:
        if not isinstance(keywords, list):
            keywords = [str(keywords)]
        
        mongo_manager = MongoDBReportManager()
        
        try:
            results = mongo_manager.get_similar_reports(keywords, limit)
            
            if not results:
                return f"No reports found matching keywords: {', '.join(keywords)}"
            
            # Format results
            formatted_results = [f"🔍 KNOWLEDGE BASE SEARCH RESULTS ({len(results)} found)"]
            formatted_results.append("=" * 50)
            
            for i, result in enumerate(results, 1):
                title = result.get('title', 'Untitled Report')
                created = result.get('created_at', 'Unknown date')
                if isinstance(created, datetime):
                    created = created.strftime('%Y-%m-%d %H:%M:%S')
                
                summary = result.get('summary', 'No summary available')
                # Truncate long summaries
                if len(summary) > 200:
                    summary = summary[:200] + "..."
                
                formatted_results.append(f"{i}. {title}")
                formatted_results.append(f"   Created: {created}")
                formatted_results.append(f"   Summary: {summary}")
                formatted_results.append("")
            
            return "\n".join(formatted_results)
            
        finally:
            mongo_manager.close_connection()
            
    except Exception as e:
        return f"Error searching knowledge base: {str(e)}" 