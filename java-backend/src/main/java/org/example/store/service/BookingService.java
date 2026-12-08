package org.example.store.service;

import lombok.RequiredArgsConstructor;
import org.example.store.exception.DuplicateResourceException;
import org.example.store.mapper.BookingMapper;
import org.example.store.model.dto.BookingCreateRequest;
import org.example.store.model.dto.BookingDTO;
import org.example.store.model.dto.CourtAvailabilityDTO;
import org.example.store.model.dto.CourtSlotAvailabilityDTO;
import org.example.store.model.entity.Booking;
import org.example.store.model.entity.BookingStatus;
import org.example.store.model.entity.Court;
import org.example.store.model.entity.Customer;
import org.example.store.repository.BookingRepo;
import org.example.store.repository.CourtRepo;
import org.example.store.repository.CustomerRepo;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class BookingService {
    /** Courts open 08:00-22:00, booked in one-hour slots. */
    public static final int OPEN_HOUR = 8;
    public static final int CLOSE_HOUR = 22;

    private static final Duration LOCK_TTL = Duration.ofSeconds(10);

    private final BookingRepo bookingRepo;
    private final CourtRepo courtRepo;
    private final CustomerRepo customerRepo;
    private final BookingMapper bookingMapper;
    private final BookingLockService bookingLockService;

    public Optional<BookingDTO> findById(Long id) {
        return bookingRepo.findById(id).map(bookingMapper::toDTO);
    }

    /**
     * Remaining capacity of one court on one day, one hourly slot per row. A slot is available when the number of
     * BOOKED bookings for it is below the court's capacity (a court can host several bookings per slot).
     */
    public CourtAvailabilityDTO getAvailability(Long courtId, LocalDate date) {
        Court court = courtRepo.findById(courtId)
                .orElseThrow(() -> new IllegalArgumentException("Court not found: " + courtId));
        int capacity = court.getCapacity() == null ? 1 : court.getCapacity();
        Map<LocalTime, Long> bookedByStart = bookingRepo
                .findByCourtIdAndBookingDateAndStatus(courtId, date, BookingStatus.BOOKED).stream()
                .collect(Collectors.groupingBy(Booking::getStartTime, Collectors.counting()));
        List<CourtSlotAvailabilityDTO> slots = new ArrayList<>();
        for (int hour = OPEN_HOUR; hour < CLOSE_HOUR; hour++) {
            LocalTime start = LocalTime.of(hour, 0);
            long bookedCount = bookedByStart.getOrDefault(start, 0L);
            slots.add(CourtSlotAvailabilityDTO.builder().startTime(start).endTime(start.plusHours(1))
                    .bookedCount(bookedCount).capacity(capacity).available(bookedCount < capacity).build());
        }
        return CourtAvailabilityDTO.builder().courtId(court.getId()).courtName(court.getName()).date(date).slots(slots)
                .build();
    }

    /**
     * Submits a booking. Duplicate protection has three layers, in order:
     * <ol>
     * <li>one Redis distributed lock per court + date + start time, so two concurrent requests for the same slot
     * serialize instead of both passing the check below;</li>
     * <li>inside the lock, an existence check for a BOOKED booking of the same slot, which throws
     * {@link DuplicateResourceException} (HTTP 409);</li>
     * <li>the {@code uk_booking_slot} unique constraint on the bookings table as a last line of defence, also mapped to
     * HTTP 409.</li>
     * </ol>
     * A CANCELLED booking does not block the slot: re-booking the same slot reactivates that row (keeping the unique
     * constraint satisfied) instead of inserting a second row for the slot.
     */
    @Transactional
    public BookingDTO create(BookingCreateRequest request) {
        if (request.getEndTime() == null || request.getStartTime() == null
                || !request.getEndTime().isAfter(request.getStartTime())) {
            throw new IllegalArgumentException("End time must be after start time.");
        }
        Court court = courtRepo.findById(request.getCourtId())
                .orElseThrow(() -> new IllegalArgumentException("Court not found: " + request.getCourtId()));
        if (!customerRepo.existsById(request.getCustomerId())) {
            throw new IllegalArgumentException("Customer not found: " + request.getCustomerId());
        }
        String lockKey = "booking:lock:court:%d:%s:%s".formatted(request.getCourtId(), request.getBookingDate(),
                request.getStartTime());
        Optional<String> lockToken = bookingLockService.tryLock(lockKey, LOCK_TTL);
        if (lockToken.isEmpty()) {
            throw new DuplicateResourceException("该时段正被其他人预约中，请稍后再试。");
        }
        try {
            List<Booking> existing = bookingRepo.findByCourtIdAndBookingDateAndStartTime(request.getCourtId(),
                    request.getBookingDate(), request.getStartTime());
            if (existing.stream().anyMatch(b -> b.getStatus() == BookingStatus.BOOKED)) {
                throw new DuplicateResourceException("该场地该时段已被预约。");
            }
            Booking booking = existing.stream().filter(b -> b.getStatus() == BookingStatus.CANCELLED).findFirst()
                    .map(cancelled -> reactivate(cancelled, request)).orElseGet(() -> {
                        Booking created = bookingMapper.toEntity(request);
                        created.setStatus(BookingStatus.BOOKED);
                        return created;
                    });
            try {
                return bookingMapper.toDTO(bookingRepo.save(booking));
            } catch (DataIntegrityViolationException ex) {
                throw new DuplicateResourceException("该场地该时段已被预约。");
            }
        } finally {
            bookingLockService.unlock(lockKey, lockToken.get());
        }
    }

    /**
     * Cancels a booking, freeing its slot for a later re-booking. Cancelling an already-cancelled booking is rejected
     * so a double-cancel is visible to the caller instead of silently succeeding.
     */
    @Transactional
    public Optional<BookingDTO> cancel(Long id) {
        return bookingRepo.findById(id).map(booking -> {
            if (booking.getStatus() == BookingStatus.CANCELLED) {
                throw new IllegalArgumentException("该预约已取消，无需重复取消。");
            }
            booking.setStatus(BookingStatus.CANCELLED);
            return bookingMapper.toDTO(bookingRepo.save(booking));
        });
    }

    private Booking reactivate(Booking cancelled, BookingCreateRequest request) {
        Customer customer = new Customer();
        customer.setId(request.getCustomerId());
        cancelled.setCustomer(customer);
        cancelled.setEndTime(request.getEndTime());
        cancelled.setStatus(BookingStatus.BOOKED);
        return cancelled;
    }
}
