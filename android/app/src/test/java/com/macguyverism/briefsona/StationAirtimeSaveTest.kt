package com.macguyverism.briefsona

import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Test

class StationAirtimeSaveTest {
    private class MemoryDao : StationDao() {
        private val records = mutableMapOf<String, StationRecord>()
        override fun observe() = flowOf(records.values.toList())
        override suspend fun allRecords() = records.values.toList()
        override suspend fun pending() = allRecords()
        override suspend fun find(id: String) = records[id]
        override suspend fun revision(id: String) = records[id]?.revision
        override suspend fun put(record: StationRecord) { records[record.id] = record }
        override suspend fun mark(id: String, revision: Long, status: String) = Unit
    }

    @Test fun segmentSaveUsesDisplayedTargetAndLineup() = runBlocking {
        val dao = MemoryDao()
        val technology = StationSegment(name = "Technology", durationSeconds = 180)
        val saved = StationProfile(name = "Evening Commute", minutes = 20)
            .withSegment(StationSegment(name = "Science", durationSeconds = 360))
            .withSegment(StationSegment(name = "Astronomy", durationSeconds = 360))
            .withSegment(StationSegment(name = "Interesting Facts", durationSeconds = 180))
            .withSegment(technology)
        dao.save(saved)
        val lineup = saved.copy(minutes = 25).withSegment(technology.copy(randomPosition = true))
        val updated = technology.copy(durationSeconds = 360, randomPosition = true)

        dao.saveSegment(lineup, updated)

        val reopened = requireNotNull(dao.find(saved.id)).decode()
        assertEquals(25, reopened.minutes)
        assertEquals(180, reopened.airtime().remaining)
        assertEquals(updated, reopened.segments.first { it.id == technology.id })
    }
}
